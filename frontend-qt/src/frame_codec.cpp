#include "frame_codec.h"
#include <QJsonArray>
#include <QJsonDocument>
#include <QRegularExpression>
#include <QSet>
#include <QStringDecoder>
#include <QtEndian>
#include <cmath>

namespace pilldj {
namespace {
int positive(const QJsonObject &object, const QString &key) {
    const auto value = object[key];
    const double n = value.toDouble(-1);
    if (!value.isDouble() || n <= 0 || n > std::numeric_limits<int>::max() ||
        std::floor(n) != n)
        throw ProtocolError("Límite inválido: " + key);
    return static_cast<int>(n);
}
// Qt's JSON object parser retains the last duplicate key. Check grammar and
// decoded keys BEFORE handing the document to it, including escaped duplicates.
class StrictJson {
  public:
    StrictJson(const QByteArray &bytes, int depth) : maximum(depth) {
        QStringDecoder decoder(QStringDecoder::Utf8, QStringConverter::Flag::Stateless);
        text = decoder(bytes);
        if (decoder.hasError())
            fail();
    }
    void check() {
        value(0);
        space();
        if (position != text.size())
            fail();
    }

  private:
    [[noreturn]] static void fail() {
        throw ProtocolError("JSON/UTF-8 inválido, duplicado o fuera de límite");
    }
    void space() {
        while (position < text.size() &&
               QStringLiteral(" \t\r\n").contains(text[position]))
            ++position;
    }
    bool take(QChar ch) {
        space();
        if (position < text.size() && text[position] == ch) {
            ++position;
            return true;
        }
        return false;
    }
    QString string() {
        space();
        const qsizetype start = position;
        if (position == text.size() || text[position++] != '"')
            fail();
        bool closed = false;
        while (position < text.size()) {
            const auto c = text[position++];
            if (c == '"') {
                closed = true;
                break;
            }
            if (c.unicode() < 32)
                fail();
            if (c == '\\') {
                if (position == text.size())
                    fail();
                ++position;
            }
        }
        if (!closed)
            fail();
        QJsonParseError error;
        const auto token = text.mid(start, position - start).toUtf8();
        const auto doc = QJsonDocument::fromJson("[" + token + "]", &error);
        if (error.error != QJsonParseError::NoError || doc.array().size() != 1 ||
            !doc.array()[0].isString())
            fail();
        const auto result = doc.array()[0].toString();
        for (qsizetype i = 0; i < result.size(); ++i) {
            if (result[i].isHighSurrogate()) {
                if (++i == result.size() || !result[i].isLowSurrogate())
                    fail();
            } else if (result[i].isLowSurrogate())
                fail();
        }
        return result;
    }
    void value(int depth) {
        if (depth > maximum)
            fail();
        space();
        if (position == text.size())
            fail();
        if (take('{')) {
            QSet<QString> keys;
            if (take('}'))
                return;
            do {
                const auto key = string();
                if (keys.contains(key))
                    fail();
                keys.insert(key);
                if (!take(':'))
                    fail();
                space();
                const auto valueStart = position;
                value(depth + 1);
                if (depth == 0 && key == "version" &&
                    text.mid(valueStart, position - valueStart) != "1")
                    fail();
                if (take('}'))
                    return;
            } while (take(','));
            fail();
        }
        if (take('[')) {
            if (take(']'))
                return;
            do {
                value(depth + 1);
                if (take(']'))
                    return;
            } while (take(','));
            fail();
        }
        if (text[position] == '"') {
            string();
            return;
        }
        const auto start = position;
        while (position < text.size() &&
               !QStringLiteral(" \t\r\n,]}").contains(text[position]))
            ++position;
        const auto token = text.mid(start, position - start);
        if (token == "true" || token == "false" || token == "null")
            return;
        static const QRegularExpression numeric(
            QStringLiteral("^-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?$"));
        bool ok = false;
        const double number = token.toDouble(&ok);
        if (!numeric.match(token).hasMatch() || !ok || !std::isfinite(number))
            fail();
    }
    QString text;
    qsizetype position = 0;
    int maximum;
};
} // namespace

FrameCodec::FrameCodec(const QJsonObject &limits)
    : m_maxMessage(positive(limits, "max_message_bytes")),
      m_readChunk(positive(limits, "read_chunk_bytes")),
      m_depth(positive(limits, "max_depth")),
      m_identifier(positive(limits, "identifier_characters")) {
    if (m_readChunk < 4)
        throw ProtocolError("Fragmento de lectura menor que la cabecera");
}
QJsonObject FrameCodec::decode(const QByteArray &body) const {
    StrictJson(body, m_depth).check();
    QJsonParseError error;
    const auto doc = QJsonDocument::fromJson(body, &error);
    if (error.error != QJsonParseError::NoError || !doc.isObject())
        throw ProtocolError("Envoltura JSON inválida");
    const auto message = doc.object();
    const QSet<QString> fields{"version", "session_id", "request_id", "kind",
                               "payload"};
    const auto keys = message.keys();
    if (QSet<QString>(keys.begin(), keys.end()) != fields ||
        !message["version"].isDouble() || message["version"].toDouble() != 1 ||
        !message["payload"].isObject())
        throw ProtocolError("Campos o versión incompatibles");
    static const QRegularExpression identifier(
        QStringLiteral("\\A[A-Za-z0-9._:-]+\\z"));
    for (const auto &field : {"session_id", "request_id"}) {
        const auto id = message[field].toString();
        if (id.isEmpty() || id.size() > m_identifier ||
            !identifier.match(id).hasMatch())
            throw ProtocolError("Identificador inválido");
    }
    const QSet<QString> kinds{"command", "result", "accepted",
                              "applied", "event",  "error"};
    if (!kinds.contains(message["kind"].toString()))
        throw ProtocolError("Clase de mensaje inválida");
    return message;
}
QByteArray FrameCodec::encode(const QJsonObject &message) const {
    QList<QJsonValue> pending{message};
    while (!pending.isEmpty()) {
        const auto value = pending.takeLast();
        if (value.isDouble() && !std::isfinite(value.toDouble()))
            throw ProtocolError("Número no finito al codificar");
        if (value.isArray()) {
            for (const auto &child : value.toArray())
                pending.append(child);
        } else if (value.isObject()) {
            const auto object = value.toObject();
            for (auto it = object.begin(); it != object.end(); ++it)
                pending.append(it.value());
        }
    }
    const auto body = QJsonDocument(message).toJson(QJsonDocument::Compact);
    if (body.isEmpty() || body.size() > m_maxMessage)
        throw ProtocolError("Tamaño de mensaje fuera de límite");
    decode(body);
    QByteArray frame(4, '\0');
    qToLittleEndian(static_cast<quint32>(body.size()), frame.data());
    return frame + body;
}
QList<QJsonObject> FrameCodec::feed(const QByteArray &chunk) {
    if (m_failed)
        throw ProtocolError("Decoder cerrado");
    QList<QJsonObject> result;
    try {
        if (chunk.size() > m_readChunk)
            throw ProtocolError("Fragmento fuera de límite");
        qsizetype offset = 0;
        while (offset < chunk.size()) {
            if (!m_length) {
                const auto count = qMin(4 - m_header.size(), chunk.size() - offset);
                m_header.append(chunk.constData() + offset, count);
                offset += count;
                if (m_header.size() != 4)
                    break;
                m_length = qFromLittleEndian<quint32>(m_header.constData());
                m_header.clear();
                if (!m_length || m_length > static_cast<quint32>(m_maxMessage))
                    throw ProtocolError("Longitud de trama fuera de límite");
            }
            const auto count = qMin(static_cast<qsizetype>(m_length) - m_body.size(),
                                    chunk.size() - offset);
            m_body.append(chunk.constData() + offset, count);
            offset += count;
            if (m_body.size() == m_length) {
                result.append(decode(m_body));
                m_body.clear();
                m_length = 0;
            }
        }
    } catch (...) {
        m_failed = true;
        m_body.clear();
        m_header.clear();
        throw;
    }
    return result;
}
void FrameCodec::finish() {
    if (m_failed || !m_header.isEmpty() || m_length) {
        m_failed = true;
        throw ProtocolError("EOF con trama incompleta o decoder cerrado");
    }
}
} // namespace pilldj
