#include "console_controller.h"
#include <QCommandLineOption>
#include <QCommandLineParser>
#include <QDir>
#include <QDateTime>
#include <QElapsedTimer>
#include <QFile>
#include <QIcon>
#include <QGuiApplication>
#include <QJsonArray>
#include <QJsonDocument>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickItem>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QSGRendererInterface>
#include <QTimer>
#include <QtTest/QTest>
#include <cstdio>
#include <windows.h>
#include <psapi.h>

namespace {
QJsonObject readJson(const QString &path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
        throw pilldj::ProtocolError("No se puede leer " + path);
    QJsonParseError error;
    const auto document = QJsonDocument::fromJson(file.readAll(), &error);
    if (error.error != QJsonParseError::NoError || !document.isObject())
        throw pilldj::ProtocolError("JSON de configuración inválido: " + path);
    return document.object();
}
QQuickItem *visualItem(QQuickItem *root, const QString &name) {
    if (root->objectName() == name)
        return root;
    for (auto child : root->childItems())
        if (auto match = visualItem(child, name))
            return match;
    return nullptr;
}
} // namespace
int main(int argc, char **argv) {
    qInstallMessageHandler(
        [](QtMsgType type, const QMessageLogContext &context, const QString &message) {
            const auto text = qFormatLogMessage(type, context, message).toUtf8();
            std::fprintf(stderr, "%s\n", text.constData());
            std::fflush(stderr);
        });
    QGuiApplication app(argc, argv);
    QQuickStyle::setStyle("Basic");
    QCommandLineParser parser;
    parser.setApplicationDescription(
        "Muestra Qt Quick de PILLDJ sobre el host local existente");
    parser.addHelpOption();
    parser.addOption(
        QCommandLineOption("root", "Raíz de recursos del proyecto", "directory"));
    parser.addOption(
        QCommandLineOption("config", "JSON de configuración compartida", "file"));
    parser.addOption(
        QCommandLineOption("endpoint", "Named pipe local existente", "name"));
    parser.addOption(QCommandLineOption(
        "qa", "Escenario QA explícito; no se usa en funcionamiento normal", "file"));
    parser.process(app);
    try {
        if (!parser.isSet("root") || !parser.isSet("config") ||
            !parser.isSet("endpoint"))
            throw pilldj::ProtocolError("Se requieren --root, --config y --endpoint");
        const auto root = QDir(parser.value("root")).absolutePath();
        auto config = readJson(parser.value("config"));
        config["native_ui"] =
            readJson(QDir(root).filePath("frontend-qt/settings.json"));
        const auto branding = readJson(QDir(root).filePath("branding.json"));
        app.setApplicationName(branding["name"].toString());
        app.setWindowIcon(QIcon(QDir(root).filePath(branding["icon_svg"].toString())));
        const auto binary = branding["binary_version"].toArray();
        QStringList version;
        for (const auto &part : binary)
            version.append(QString::number(part.toInt()));
        app.setApplicationVersion(version.join('.'));
        pilldj::ConsoleController controller(config, branding, parser.value("endpoint"),
                                             root);
        QQmlApplicationEngine engine;
        engine.loadFromModule("PillDJ", "Main");
        if (engine.rootObjects().isEmpty())
            return 1;
        auto window = qobject_cast<QQuickWindow *>(engine.rootObjects().front());
        if (!window)
            throw pilldj::ProtocolError("La raíz QML no es una ventana Quick");
        QObject::connect(&app, &QCoreApplication::aboutToQuit, &controller,
                         &pilldj::ConsoleController::releaseGestures);
        QJsonObject evidence;
        QJsonArray observations, replies, frameIntervals;
        QElapsedTimer clock;
        clock.start();
        qint64 lastFrame = 0;
        QObject measurementLifetime;
        QObject::connect(
            window, &QQuickWindow::frameSwapped, &measurementLifetime, [&]() {
                const auto now = clock.nsecsElapsed();
                if (lastFrame && parser.isSet("qa"))
                    frameIntervals.append(static_cast<double>(now - lastFrame) / 1e6);
                lastFrame = now;
            });
        QTimer qaTimer;
        if (parser.isSet("qa")) {
            const auto qa = readJson(parser.value("qa"));
            const auto script = qa["steps"].toArray();
            const auto durationMs = qa["duration_ms"].toInt();
            if (durationMs <= 0 ||
                durationMs >
                    config["verification"].toObject()["timeout_seconds"].toDouble() *
                        1000 ||
                qa["report"].toString().isEmpty())
                throw pilldj::ProtocolError("Escenario QA incompleto");
            QObject::connect(&controller, &pilldj::ConsoleController::observedReply,
                             &measurementLifetime,
                             [&](const QString &tag, const QJsonObject &response) {
                                 if (tag != "state" && !tag.startsWith("wave:"))
                                     replies.append(QJsonObject{
                                         {"tag", tag}, {"response", response}});
                             });
            QObject::connect(
                &qaTimer, &QTimer::timeout, &app,
                [&, qa, script, durationMs, nextStep = 0]() mutable {
                    while (controller.connected() && nextStep < script.size() &&
                           clock.elapsed() >=
                               script[nextStep].toObject()["at_ms"].toInt()) {
                        const auto step = script[nextStep++].toObject();
                        const auto operation = step["operation"].toString();
                        if (operation == "command")
                            controller.command(
                                step["payload"].toObject().toVariantMap());
                        else if (operation == "transport")
                            controller.transport(step["deck"].toString(),
                                                 step["transport"].toString());
                        else if (operation == "pad")
                            controller.pad(step["deck"].toString(),
                                           step["slot"].toInt(),
                                           step["pressed"].toBool(), false);
                        else if (operation == "jog")
                            controller.jog(step["deck"].toString(),
                                           step["phase"].toString(),
                                           step["turns"].toDouble(), true);
                        else if (operation == "click") {
                            if (auto item = visualItem(window->contentItem(),
                                                       step["object"].toString())) {
                                const auto point =
                                    item->mapToScene(QPointF(item->width() / 2,
                                                             item->height() / 2))
                                        .toPoint();
                                QTest::mouseClick(window, Qt::LeftButton,
                                                  Qt::NoModifier, point);
                            } else
                                evidence["missing_control"] = step["object"];
                        } else if (operation == "pause_ui") {
                            const auto pauseMs = step["milliseconds"].toInt();
                            if (pauseMs <= 0 || pauseMs > durationMs) {
                                evidence["invalid_pause"] = true;
                                continue;
                            }
                            const auto utcStart = QDateTime::currentMSecsSinceEpoch();
                            const auto begin = clock.nsecsElapsed();
                            QThread::msleep(static_cast<unsigned long>(pauseMs));
                            evidence["ui_pause"] = QJsonObject{
                                {"began_utc_ms", static_cast<double>(utcStart)},
                                {"ended_utc_ms",
                                 static_cast<double>(
                                     QDateTime::currentMSecsSinceEpoch())},
                                {"elapsed_ms",
                                 static_cast<double>(clock.nsecsElapsed() - begin) /
                                     1e6}};
                        } else if (operation == "overlay") {
                            window->setProperty("expandedLibrary",
                                                step["visible"].toBool());
                        } else if (operation == "resize") {
                            window->showNormal();
                            window->resize(step["width"].toInt(),
                                           step["height"].toInt());
                        } else if (operation == "capture") {
                            const auto image = window->grabWindow();
                            evidence[step["name"].toString()] =
                                image.save(step["path"].toString());
                            QJsonObject rectangles;
                            for (const auto &name : {"deckA", "mixer", "deckB"}) {
                                if (auto item =
                                        visualItem(window->contentItem(), name)) {
                                    const auto rectangle =
                                        item->mapRectToScene(item->boundingRect());
                                    rectangles[name] = QJsonArray{
                                        rectangle.x(), rectangle.y(), rectangle.width(),
                                        rectangle.height()};
                                }
                            }
                            evidence[step["name"].toString() + "_console_geometry"] =
                                rectangles;
                            if (step["name"].toString() == "overlay_saved") {
                                const auto overview =
                                    visualItem(window->contentItem(), "overviewStrip");
                                const auto overlay = visualItem(window->contentItem(),
                                                                "expandedLibrary");
                                evidence["overlay_below_overview"] =
                                    overview && overlay &&
                                    overlay->y() >= overview->y() + overview->height();
                                bool transports = true;
                                for (const auto &name :
                                     {"overlayPlayA", "overlayPlayB"}) {
                                    const auto item =
                                        visualItem(window->contentItem(), name);
                                    transports = transports && item &&
                                                 item->isVisible() && item->isEnabled();
                                }
                                evidence["overlay_transport_visible"] = transports;
                            }
                            if (step["name"].toString() == "narrow_saved") {
                                double smallest = window->width();
                                for (const auto &deck :
                                     {QStringLiteral("A"), QStringLiteral("B")}) {
                                    for (const auto &control :
                                         {"gain", "high", "mid", "low"}) {
                                        const auto dial =
                                            visualItem(window->contentItem(),
                                                       deck + control + "Dial");
                                        smallest =
                                            dial ? qMin(smallest, qMin(dial->width(),
                                                                       dial->height()))
                                                 : 0;
                                    }
                                }
                                bool labelsComplete = true;
                                const auto slotCount = config["effects"]
                                                           .toObject()["launcher"]
                                                           .toObject()["assignments"]
                                                           .toArray()
                                                           .size();
                                for (int slot = 0; slot < slotCount; ++slot) {
                                    const auto label = visualItem(
                                        window->contentItem(),
                                        "effectLabel" + QString::number(slot));
                                    labelsComplete =
                                        labelsComplete && label &&
                                        !label->property("truncated").toBool();
                                }
                                evidence["compact_eq_dial_min_pixels"] = smallest;
                                evidence["compact_fx_labels_untruncated"] =
                                    labelsComplete;
                            }
                        }
                    }
                    if (controller.connected())
                        observations.append(
                            QJsonObject{{"at_ms", static_cast<double>(clock.elapsed())},
                                        {"state", controller.snapshot()}});
                    if (clock.elapsed() >= durationMs) {
                        qaTimer.stop();
                        evidence["source"] = "Qt Quick native window; QA scenario with "
                                             "explicit test fixtures";
                        evidence["observations"] = observations;
                        evidence["replies"] = replies;
                        evidence["frame_swapped_intervals_ms"] = frameIntervals;
                        evidence["frame_metric_limit"] =
                            "Submission callback intervals; not physical display "
                            "latency or continuous FPS guarantee";
                        evidence["graphics_api"] = static_cast<int>(
                            window->rendererInterface()->graphicsApi());
                        evidence["frontend_pid"] =
                            static_cast<double>(GetCurrentProcessId());
                        PROCESS_MEMORY_COUNTERS_EX memory{};
                        memory.cb = sizeof(memory);
                        if (GetProcessMemoryInfo(
                                GetCurrentProcess(),
                                reinterpret_cast<PROCESS_MEMORY_COUNTERS *>(&memory),
                                sizeof(memory)))
                            evidence["frontend_private_bytes"] =
                                static_cast<double>(memory.PrivateUsage);
                        evidence["last_error"] = controller.error();
                        evidence["steps_attempted"] = nextStep;
                        const auto capturePath = qa["report"].toString();
                        QFile report(capturePath);
                        if (!report.open(QIODevice::WriteOnly) ||
                            report.write(QJsonDocument(evidence).toJson()) < 0)
                            app.exit(2);
                        else
                            app.quit();
                    }
                });
            qaTimer.start(config["ui"].toObject()["refresh_ms"].toInt());
        }
        controller.start();
        return app.exec();
    } catch (const std::exception &error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 1;
    }
}
