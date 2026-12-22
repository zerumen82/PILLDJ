#pragma once
#include <QByteArray>
#include <QJsonObject>
#include <QList>
#include <stdexcept>

namespace pilldj {
class ProtocolError : public std::runtime_error {
  public:
    explicit ProtocolError(const QString &message)
        : std::runtime_error(message.toStdString()) {}
};
class FrameCodec {
  public:
    explicit FrameCodec(const QJsonObject &limits);
    QByteArray encode(const QJsonObject &message) const;
    QList<QJsonObject> feed(const QByteArray &chunk);
    void finish();
    int readChunkBytes() const {
        return m_readChunk;
    }
    int maxMessageBytes() const {
        return m_maxMessage;
    }

  private:
    QJsonObject decode(const QByteArray &body) const;
    int m_maxMessage, m_readChunk, m_depth, m_identifier;
    QByteArray m_header, m_body;
    quint32 m_length = 0;
    bool m_failed = false;
};
} // namespace pilldj
