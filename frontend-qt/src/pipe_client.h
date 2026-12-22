#pragma once
#include "frame_codec.h"
#include <QLocalSocket>

namespace pilldj {
class PipeClient {
  public:
    explicit PipeClient(const QJsonObject &config);
    ~PipeClient();
    void connect(const QString &endpoint);
    QJsonObject request(const QJsonObject &payload);
    quint32 serverPid() const {
        return m_serverPid;
    }
    void close();

  private:
    QLocalSocket m_socket;
    FrameCodec m_codec;
    QString m_session;
    int m_timeoutMs, m_pollMs;
    quint32 m_serverPid = 0;
};
} // namespace pilldj
