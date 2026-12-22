#include "console_controller.h"
#include <QFile>
#include <QJsonDocument>
#include <QtTest>

namespace pilldj {
class ConsoleControllerTests : public QObject {
    Q_OBJECT
  private:
    static QJsonObject settings() {
        QFile file(QStringLiteral(PILLDJ_SOURCE_ROOT "/config.json"));
        if (!file.open(QIODevice::ReadOnly))
            qFatal("Config QA no disponible");
        return QJsonDocument::fromJson(file.readAll()).object();
    }
    static QJsonObject reply(QJsonObject payload) {
        return {{"kind", "result"}, {"payload", payload}};
    }
  private slots:
    void revisionsAreValuesAndOldPageIsRetried() {
        ConsoleController controller(settings(), {}, "", "");
        controller.handle("hello", reply({}));
        controller.handle("state", reply({{"library", QJsonObject{{"revision", 1}}}}));
        controller.handle("state", reply({{"library", QJsonObject{{"revision", 2}}}}));
        controller.handle(
            "library", reply({{"revision", 1},
                              {"scope", "collection"},
                              {"offset", 0},
                              {"rows", QJsonArray{QJsonObject{{"path", "old.wav"}}}}}));
        QCOMPARE(controller.library()->rowCount(), 0);
        QVERIFY(controller.m_queryPending);
        controller.handle(
            "library",
            reply({{"revision", 2},
                   {"scope", "collection"},
                   {"offset", 0},
                   {"rows", QJsonArray{QJsonObject{{"path", "current.wav"}}}}}));
        QCOMPARE(controller.library()->rowCount(), 1);
        QCOMPARE(controller.rowId(0), "current.wav");
    }
    void searchChangeDuringRequestIsReconciled() {
        ConsoleController controller(settings(), {}, "", "");
        controller.handle("hello", reply({}));
        controller.queryLibrary("collection", "old", 0);
        controller.queryLibrary("collection", "new", 0);
        controller.handle(
            "library", reply({{"revision", 0},
                              {"scope", "collection"},
                              {"offset", 0},
                              {"rows", QJsonArray{QJsonObject{{"path", "old.wav"}}}}}));
        QCOMPARE(controller.library()->rowCount(), 0);
        QVERIFY(controller.m_queryPending);
        QCOMPARE(controller.m_querySent["text"].toString(), "new");
    }
    void rapidPressReleasePressKeepsBothTokensSeparate() {
        ConsoleController controller(settings(), {}, "", "");
        controller.handle("hello", reply({}));
        controller.pad("A", 0, true, false);
        const auto first = controller.m_activeGestures.value("pad:A:0");
        controller.pad("A", 0, false, false);
        controller.pad("A", 0, true, false);
        const auto second = controller.m_activeGestures.value("pad:A:0");
        QVERIFY(!first.isEmpty() && first != second);
        controller.handle("gesture:" + first, reply({{"gesture_id", "first-token"}}));
        QCOMPARE(controller.m_activeGestures.value("pad:A:0"), second);
        QVERIFY(!controller.m_gestures.contains(first));
        controller.handle("gesture:" + second, reply({{"gesture_id", "second-token"}}));
        QVERIFY(controller.m_gestures[second].held);
        controller.pad("A", 0, false, false);
        QVERIFY(controller.m_gestures.isEmpty());
        const auto queued = controller.m_worker.m_queue;
        QCOMPARE(queued.size(), 4);
        QCOMPARE(queued[2].payload["gesture_id"].toString(), "first-token");
        QCOMPARE(queued[3].payload["gesture_id"].toString(), "second-token");
    }
    void invalidPressLeavesNoHeldControl() {
        ConsoleController controller(settings(), {}, "", "");
        controller.handle("hello", reply({}));
        controller.pad("A", 0, true, false);
        const auto id = controller.m_activeGestures.value("pad:A:0");
        controller.handle("gesture:" + id, reply({{"gesture_id", QJsonValue::Null}}));
        QVERIFY(controller.m_gestures.isEmpty());
        QVERIFY(controller.m_activeGestures.isEmpty());
        controller.pad("A", 0, true, false);
        QVERIFY(controller.m_activeGestures.contains("pad:A:0"));
    }
    void disconnectInvalidatesTelemetryAndGestures() {
        ConsoleController controller(settings(), {}, "", "");
        controller.handle("hello", reply({}));
        controller.pad("A", 0, true, false);
        controller.m_worker.failed("Pipe disconnected");
        QVERIFY(!controller.connected());
        QVERIFY(controller.snapshot().isEmpty());
        QVERIFY(controller.m_gestures.isEmpty());
        QVERIFY(controller.m_activeGestures.isEmpty());
    }
};
} // namespace pilldj
QTEST_GUILESS_MAIN(pilldj::ConsoleControllerTests)
#include "controller_tests.moc"
