#include "frame_codec.h"
#include <QCoreApplication>
#include <QJsonArray>
#include <QtTest>

using namespace pilldj;
class CodecTests : public QObject {
    Q_OBJECT
  private slots:
    void fragmentation() {
        const QJsonObject message{
            {"version", 1},
            {"session_id", "native"},
            {"request_id", "unicode"},
            {"kind", "command"},
            {"payload", QJsonObject{{"action", "hello"},
                                    {"text", QString::fromUtf8("Música 🎛")}}}};
        FrameCodec codec(limits());
        const auto frame = codec.encode(message);
        QList<QJsonObject> decoded;
        for (char byte : frame)
            decoded.append(codec.feed(QByteArray(1, byte)));
        QCOMPARE(decoded, QList<QJsonObject>{message});
        codec.finish();
    }
    void rejectsMalformed_data() {
        QTest::addColumn<QByteArray>("body");
        QTest::newRow("duplicate") << QByteArray(R"({"version":1,"version":1})");
        QTest::newRow("escaped duplicate") << QByteArray(R"({"a":1,"\u0061":2})");
        QTest::newRow("nan") << QByteArray(R"({"a":NaN})");
        QTest::newRow("infinity") << QByteArray(R"({"a":1e9999})");
        QTest::newRow("utf8") << QByteArray("{\"a\":\"\xff\"}");
        QTest::newRow("surrogate") << QByteArray(R"({"a":"\ud800"})");
        QTest::newRow("extra wrapper") << QByteArray(
            R"({"version":1,"session_id":"a","request_id":"b","kind":"result","payload":{},"extra":0})");
        QTest::newRow("boolean version") << QByteArray(
            R"({"version":true,"session_id":"a","request_id":"b","kind":"result","payload":{}})");
        QTest::newRow("bad ID") << QByteArray(
            R"({"version":1,"session_id":"a/b","request_id":"b","kind":"result","payload":{}})");
        QTest::newRow("newline ID") << QByteArray(
            R"({"version":1,"session_id":"a\n","request_id":"b","kind":"result","payload":{}})");
        QTest::newRow("float version") << QByteArray(
            R"({"version":1.0,"session_id":"a","request_id":"b","kind":"result","payload":{}})");
        QTest::newRow("exponent version") << QByteArray(
            R"({"version":1e0,"session_id":"a","request_id":"b","kind":"result","payload":{}})");
    }
    void rejectsMalformed() {
        QFETCH(QByteArray, body);
        const QString tag = QString::fromLatin1(QTest::currentDataTag());
        if (QStringList{"duplicate", "escaped duplicate", "nan", "infinity", "utf8",
                        "surrogate"}
                .contains(tag))
            body =
                QByteArray(
                    R"({"version":1,"session_id":"a","request_id":"b","kind":"result","payload":)") +
                body + '}';
        FrameCodec codec(limits());
        QVERIFY_THROWS_EXCEPTION(ProtocolError, codec.feed(frame(body)));
        QVERIFY_THROWS_EXCEPTION(ProtocolError, codec.feed({}));
    }
    void incomplete() {
        FrameCodec codec(limits());
        codec.feed(QByteArray(1, '\x20'));
        QVERIFY_THROWS_EXCEPTION(ProtocolError, codec.finish());
    }
    void nonfiniteEncodeIsNotSilentlyNull() {
        FrameCodec codec(limits());
        const QJsonObject message{{"version", 1},
                                  {"session_id", "a"},
                                  {"request_id", "b"},
                                  {"kind", "command"},
                                  {"payload", QJsonObject{{"value", qQNaN()}}}};
        QVERIFY_THROWS_EXCEPTION(ProtocolError, codec.encode(message));
    }
    void limitsAndConcatenation() {
        FrameCodec codec(limits());
        const QJsonObject m{{"version", 1},
                            {"session_id", "a"},
                            {"request_id", "b"},
                            {"kind", "result"},
                            {"payload", QJsonObject{}}};
        const auto f = codec.encode(m);
        QCOMPARE(codec.feed(f + f).size(), 2);
        auto small = limits();
        small["max_message_bytes"] = 1;
        FrameCodec limited(small);
        QVERIFY_THROWS_EXCEPTION(ProtocolError, limited.feed(f.left(4)));
        auto shallow = limits();
        shallow["max_depth"] = 1;
        FrameCodec nested(shallow);
        auto deep = m;
        deep["payload"] = QJsonObject{{"child", true}};
        QVERIFY_THROWS_EXCEPTION(ProtocolError, nested.feed(codec.encode(deep)));
    }
    void configuration() {
        QVERIFY_THROWS_EXCEPTION(ProtocolError, FrameCodec{QJsonObject{}});
        auto invalid = limits();
        invalid["max_depth"] = -1;
        QVERIFY_THROWS_EXCEPTION(ProtocolError, FrameCodec{invalid});
    }

  private:
    static QJsonObject limits() {
        return {{"max_message_bytes", 4096},
                {"read_chunk_bytes", 4096},
                {"max_depth", 24},
                {"identifier_characters", 128}};
    }
    static QByteArray frame(const QByteArray &body) {
        QByteArray result(4, '\0');
        const auto size = static_cast<quint32>(body.size());
        for (int i = 0; i < 4; ++i)
            result[i] = static_cast<char>((size >> (8 * i)) & 255);
        return result + body;
    }
};
QTEST_GUILESS_MAIN(CodecTests)
#include "codec_tests.moc"
