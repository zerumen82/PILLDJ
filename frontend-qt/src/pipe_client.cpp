#include "pipe_client.h"
#include <QDeadlineTimer>
#include <QRegularExpression>
#include <QThread>
#include <QUuid>
#include <limits>
#include <windows.h>

namespace pilldj {
namespace {
int milliseconds(const QJsonValue &value) {
    const double seconds = value.toDouble(-1);
    if (!value.isDouble() || seconds <= 0 ||
        seconds > std::numeric_limits<int>::max() / 1000.)
        throw ProtocolError("Tiempo de IPC inválido");
    return qMax(1, static_cast<int>(seconds * 1000));
}
QString winError(const QString &operation, DWORD error) {
    return operation + ": Win32 " + QString::number(error);
}
} // namespace
PipeClient::PipeClient(const QJsonObject &config)
    : m_codec(config["backend"].toObject()["protocol"].toObject()),
      m_session(QUuid::createUuid().toString(QUuid::Id128)),
      m_timeoutMs(milliseconds(
          config["backend"].toObject()["ipc"].toObject()["request_timeout_seconds"])),
      m_pollMs(milliseconds(
          config["backend"].toObject()["ipc"].toObject()["io_poll_seconds"])) {
    m_socket.setReadBufferSize(m_codec.maxMessageBytes() + 4LL);
}
PipeClient::~PipeClient() {
    close();
}
void PipeClient::close() {
    m_socket.abort();
}
void PipeClient::connect(const QString &endpoint) {
    static const QRegularExpression name(QStringLiteral("\\A[A-Za-z0-9._-]{1,200}\\z"));
    if (!endpoint.startsWith(QStringLiteral("\\\\.\\pipe\\")) ||
        !name.match(endpoint.mid(9)).hasMatch())
        throw ProtocolError("Se requiere un endpoint local explícito");
    QDeadlineTimer deadline(m_timeoutMs);
    HANDLE handle = INVALID_HANDLE_VALUE;
    while (!deadline.hasExpired()) {
        handle = CreateFileW(reinterpret_cast<LPCWSTR>(endpoint.utf16()),
                             FILE_READ_DATA | FILE_WRITE_DATA | SYNCHRONIZE, 0, nullptr,
                             OPEN_EXISTING, FILE_FLAG_OVERLAPPED, nullptr);
        if (handle != INVALID_HANDLE_VALUE)
            break;
        const DWORD error = GetLastError();
        if (error != ERROR_FILE_NOT_FOUND && error != ERROR_PIPE_BUSY)
            throw ProtocolError(winError("CreateFileW", error));
        QThread::msleep(static_cast<unsigned long>(
            qMin<qint64>(m_pollMs, qMax<qint64>(1, deadline.remainingTime()))));
    }
    if (handle == INVALID_HANDLE_VALUE)
        throw ProtocolError("Timeout conectando al backend");
    ULONG pid = 0;
    if (!GetNamedPipeServerProcessId(handle, &pid)) {
        const auto error = GetLastError();
        CloseHandle(handle);
        throw ProtocolError(winError("Peer PID", error));
    }
    if (!m_socket.setSocketDescriptor(reinterpret_cast<qintptr>(handle),
                                      QLocalSocket::ConnectedState,
                                      QIODevice::ReadWrite)) {
        CloseHandle(handle);
        throw ProtocolError("No se pudo adoptar el HANDLE del pipe");
    }
    m_serverPid = pid;
}
QJsonObject PipeClient::request(const QJsonObject &payload) {
    const auto id = QUuid::createUuid().toString(QUuid::Id128);
    const QJsonObject message{{"version", 1},
                              {"session_id", m_session},
                              {"request_id", id},
                              {"kind", "command"},
                              {"payload", payload}};
    const auto frame = m_codec.encode(message);
    QDeadlineTimer deadline(m_timeoutMs);
    auto remaining = [&]() {
        const auto ms = deadline.remainingTime();
        if (ms <= 0)
            throw ProtocolError(
                "Timeout IPC; ejecución desconocida, sin reenvío automático");
        return static_cast<int>(ms);
    };
    try {
        if (m_socket.state() != QLocalSocket::ConnectedState ||
            m_socket.write(frame) != frame.size())
            throw ProtocolError("Pipe desconectado al enviar");
        while (m_socket.bytesToWrite() > 0) {
            if (!m_socket.waitForBytesWritten(remaining()))
                throw ProtocolError("Fallo de escritura: " + m_socket.errorString());
        }
        for (;;) {
            if (!m_socket.bytesAvailable() && !m_socket.waitForReadyRead(remaining()))
                throw ProtocolError(
                    "Fallo/timeout de lectura; ejecución desconocida: " +
                    m_socket.errorString());
            const auto bytes = m_socket.read(m_codec.readChunkBytes());
            if (bytes.isEmpty()) {
                m_codec.finish();
                throw ProtocolError("EOF del backend");
            }
            const auto replies = m_codec.feed(bytes);
            if (replies.isEmpty())
                continue;
            if (replies.size() != 1)
                throw ProtocolError("Respuesta múltiple inesperada");
            const auto reply = replies.front();
            if (reply["session_id"].toString() != m_session ||
                reply["request_id"].toString() != id ||
                !QStringList{"result", "accepted", "error"}.contains(
                    reply["kind"].toString()))
                throw ProtocolError("Respuesta de otra petición/sesión/clase");
            return reply;
        }
    } catch (...) {
        close();
        throw;
    }
}
} // namespace pilldj
