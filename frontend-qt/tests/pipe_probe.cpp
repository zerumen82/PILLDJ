#include "pipe_client.h"
#include <QCoreApplication>
#include <QElapsedTimer>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <cstdio>

int main(int argc, char **argv) {
    QCoreApplication app(argc, argv);
    if (app.arguments().size() != 5) {
        std::fprintf(stderr,
                     "Usage: pilldj_pipe_probe config endpoint script report\n");
        return 2;
    }
    const auto args = app.arguments();
    QFile configFile(args[1]), scriptFile(args[3]);
    if (!configFile.open(QIODevice::ReadOnly) || !scriptFile.open(QIODevice::ReadOnly))
        return 2;
    const auto config = QJsonDocument::fromJson(configFile.readAll()).object();
    const auto commands = QJsonDocument::fromJson(scriptFile.readAll()).array();
    QJsonObject report;
    QJsonArray replies;
    try {
        pilldj::PipeClient client(config);
        client.connect(args[2]);
        report["server_pid"] = static_cast<double>(client.serverPid());
        report["hello"] = client.request({{"action", "hello"}});
        for (const auto &command : commands) {
            QElapsedTimer timer;
            timer.start();
            const auto response = client.request(command.toObject());
            replies.append(QJsonObject{
                {"response", response},
                {"rtt_ms", static_cast<double>(timer.nsecsElapsed()) / 1e6}});
        }
        report["replies"] = replies;
        report["transport_completed"] = true;
    } catch (const std::exception &error) {
        report["transport_completed"] = false;
        report["error"] = QString::fromUtf8(error.what());
    }
    QFile output(args[4]);
    if (!output.open(QIODevice::WriteOnly))
        return 2;
    output.write(QJsonDocument(report).toJson());
    return report["transport_completed"].toBool() ? 0 : 1;
}
