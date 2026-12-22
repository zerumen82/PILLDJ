#pragma once
#include "pipe_client.h"
#include <QAbstractTableModel>
#include <QJsonArray>
#include <QMutex>
#include <QQmlEngine>
#include <QQueue>
#include <QThread>
#include <QUrl>
#include <QWaitCondition>
#include <QtQml/qqmlregistration.h>
#include <atomic>

namespace pilldj {
struct WorkRequest {
    QString tag;
    QJsonObject payload;
};
class ClientWorker : public QThread {
    Q_OBJECT
    friend class ConsoleControllerTests;

  public:
    ClientWorker(QJsonObject config, QString endpoint, QObject *parent = nullptr);
    ~ClientWorker() override;
    bool enqueue(const WorkRequest &request);
    QJsonObject takeLatestState();
    void stop();
  signals:
    void reply(QString tag, QJsonObject response);
    void failed(QString error);
    void stateAvailable();

  protected:
    void run() override;

  private:
    QJsonObject m_config;
    QString m_endpoint;
    QMutex m_mutex;
    QWaitCondition m_wake;
    QQueue<WorkRequest> m_queue;
    std::atomic_bool m_stop{false};
    int m_limit;
    QJsonObject m_latestState;
    bool m_stateSignalPending = false;
};
class LibraryModel : public QAbstractTableModel {
    Q_OBJECT
    QML_ELEMENT
    QML_UNCREATABLE("Modelo propiedad del backend")
  public:
    explicit LibraryModel(QObject *parent = nullptr) : QAbstractTableModel(parent) {}
    int rowCount(const QModelIndex &parent = {}) const override {
        return parent.isValid() ? 0 : static_cast<int>(m_rows.size());
    }
    int columnCount(const QModelIndex &parent = {}) const override {
        return parent.isValid() ? 0 : 6;
    }
    QVariant data(const QModelIndex &index, int role) const override;
    QHash<int, QByteArray> roleNames() const override;
    void setRows(QJsonArray rows);
    QJsonObject row(int index) const;

  private:
    QJsonArray m_rows;
};
class ConsoleController : public QObject {
    Q_OBJECT
    friend class ConsoleControllerTests;
    QML_NAMED_ELEMENT(Backend)
    QML_SINGLETON
    Q_PROPERTY(QVariantMap settings READ settings CONSTANT)
    Q_PROPERTY(QVariantMap branding READ branding CONSTANT)
    Q_PROPERTY(QVariantMap state READ state NOTIFY stateChanged)
    Q_PROPERTY(QVariantMap hello READ hello NOTIFY stateChanged)
    Q_PROPERTY(QVariantMap waves READ waves NOTIFY wavesChanged)
    Q_PROPERTY(bool connected READ connected NOTIFY stateChanged)
    Q_PROPERTY(QString error READ error NOTIFY stateChanged)
    Q_PROPERTY(pilldj::LibraryModel *library READ library CONSTANT)
    Q_PROPERTY(QVariantMap page READ page NOTIFY pageChanged)
  public:
    static ConsoleController *create(QQmlEngine *engine, QJSEngine *scriptEngine);
    ConsoleController(QJsonObject settings, QJsonObject branding, QString endpoint,
                      QString root, QObject *parent = nullptr);
    ~ConsoleController() override;
    QVariantMap settings() const {
        return m_settingsView;
    }
    QVariantMap branding() const {
        return m_brandingView;
    }
    QVariantMap state() const {
        return m_stateView;
    }
    QVariantMap hello() const {
        return m_hello.toVariantMap();
    }
    QVariantMap waves() const {
        return m_waves.toVariantMap();
    }
    bool connected() const {
        return m_connected;
    }
    QString error() const {
        return m_error;
    }
    LibraryModel *library() {
        return &m_library;
    }
    QVariantMap page() const {
        return m_page.toVariantMap();
    }
    Q_INVOKABLE QString asset(const QString &relative) const;
    Q_INVOKABLE void command(const QVariantMap &payload);
    Q_INVOKABLE void transport(const QString &deck, const QString &operation,
                               double seconds = 0);
    Q_INVOKABLE void setControl(const QString &deck, const QString &control,
                                double value);
    Q_INVOKABLE void setCrossfade(double value);
    Q_INVOKABLE void syncDeck(const QString &deck);
    Q_INVOKABLE void loadFile(const QString &deck, const QUrl &path);
    Q_INVOKABLE void queryLibrary(const QString &scope, const QString &text,
                                  int offset);
    Q_INVOKABLE void loadRow(int row, const QString &deck);
    Q_INVOKABLE void mixRow(int row, const QString &operation, int destination = 0);
    Q_INVOKABLE void pad(const QString &deck, int slot, bool pressed, bool clear);
    Q_INVOKABLE void fxButton(int slot, bool pressed);
    Q_INVOKABLE void jog(const QString &deck, const QString &phase, double turns,
                         bool platter);
    Q_INVOKABLE void releaseGestures();
    Q_INVOKABLE void dismissError();
    Q_INVOKABLE QString rowId(int row) const;
    Q_INVOKABLE int rowCount() const {
        return m_library.rowCount();
    }
    Q_INVOKABLE QVariantList drives() const;
    Q_INVOKABLE QVariantList listFolders(const QString &path) const;
    Q_INVOKABLE bool isDir(const QString &path) const;
    void start();
    QJsonObject snapshot() const {
        return m_state;
    }
  signals:
    void stateChanged();
    void wavesChanged();
    void pageChanged();
    void observedReply(QString tag, QJsonObject response);

  private:
    static ConsoleController *s_instance;
    struct Gesture {
        QJsonObject begin;
        QJsonObject release;
        QString token;
        bool held = true;
        double turns = 0;
    };
    bool submit(QString tag, QJsonObject payload);
    QJsonObject track(const QString &deck) const;
    void gesturePress(const QString &key, QJsonObject begin, QJsonObject release);
    void gestureRelease(const QString &key);
    void finishGesture(const QString &id);
    void requestNavList(const QString &scope, int offset);
    void publishNavigation();
    void handle(QString tag, QJsonObject response);
    QJsonObject m_settings, m_branding, m_state, m_hello, m_waves, m_page;
    QVariantMap m_settingsView, m_brandingView, m_stateView;
    QJsonObject m_query{{"scope", "collection"}, {"text", ""}, {"offset", 0}};
    QJsonObject m_querySent;
    QString m_root, m_error;
    bool m_connected = false, m_queryPending = false;
    LibraryModel m_library;
    ClientWorker m_worker;
    QHash<QString, QString> m_waveTracks;
    QHash<QString, Gesture> m_gestures;
    QHash<QString, QString> m_activeGestures;
    QJsonArray m_navCollection;
    QJsonArray m_navMix;
    QJsonArray m_navCollectionFull;
    QJsonArray m_navMixFull;
    bool m_navCollectionReady = false;
    bool m_navMixReady = false;
    double m_navRevision = -1;
    bool m_navCollectPending = false;
    bool m_navMixPending = false;
    double m_navSeenRevision = -1;
};
} // namespace pilldj
