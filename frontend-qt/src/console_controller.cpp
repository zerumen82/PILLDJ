#include "console_controller.h"
#include <QDeadlineTimer>
#include <QDir>
#include <QElapsedTimer>
#include <QJsonArray>
#include <QQmlEngine>
#include <QUrl>
#include <QUuid>
#include <QDebug>
#include <QJsonDocument>
#include <cmath>

namespace pilldj {
ConsoleController *ConsoleController::s_instance = nullptr;
ConsoleController *ConsoleController::create(QQmlEngine *, QJSEngine *) {
    if (!s_instance)
        qFatal("Backend nativo no inicializado");
    QQmlEngine::setObjectOwnership(s_instance, QQmlEngine::CppOwnership);
    return s_instance;
}
ClientWorker::ClientWorker(QJsonObject config, QString endpoint, QObject *parent)
    : QThread(parent), m_config(std::move(config)), m_endpoint(std::move(endpoint)),
      m_limit(m_config["backend"]
                  .toObject()["coordinator"]
                  .toObject()["queue_size"]
                  .toInt()) {
    if (m_limit <= 0)
        throw ProtocolError("Cola IPC sin límite válido");
}
ClientWorker::~ClientWorker() {
    stop();
    wait();
}
void ClientWorker::stop() {
    m_stop.store(true);
    m_wake.wakeAll();
}
bool ClientWorker::enqueue(const WorkRequest &request) {
    QMutexLocker lock(&m_mutex);
    if (m_stop.load() || m_queue.size() >= m_limit)
        return false;
    m_queue.enqueue(request);
    m_wake.wakeOne();
    return true;
}
QJsonObject ClientWorker::takeLatestState() {
    QMutexLocker lock(&m_mutex);
    m_stateSignalPending = false;
    return std::exchange(m_latestState, {});
}
void ClientWorker::run() {
    try {
        PipeClient client(m_config);
        client.connect(m_endpoint);
        const auto hello = client.request({{"action", "hello"}});
        if (hello["kind"] != "result")
            throw ProtocolError("El host rechazó hello");
        emit reply("hello", hello);
        const auto refresh = m_config["ui"].toObject()["refresh_ms"].toInt();
        if (refresh <= 0)
            throw ProtocolError("Refresco UI inválido");
        QElapsedTimer clock;
        clock.start();
        qint64 nextPoll = 0;
        while (!m_stop.load()) {
            WorkRequest work;
            {
                QMutexLocker lock(&m_mutex);
                if (!m_queue.isEmpty())
                    work = m_queue.dequeue();
            }
            if (!work.tag.isEmpty())
                emit reply(work.tag, client.request(work.payload));
            if (clock.elapsed() >= nextPoll && !m_stop.load()) {
                const auto state = client.request({{"action", "get_state"}});
                bool notify = false;
                {
                    QMutexLocker lock(&m_mutex);
                    m_latestState = state;
                    notify = !m_stateSignalPending;
                    m_stateSignalPending = true;
                }
                if (notify)
                    emit stateAvailable();
                nextPoll = clock.elapsed() + refresh;
            }
            QMutexLocker lock(&m_mutex);
            if (m_queue.isEmpty() && !m_stop.load())
                m_wake.wait(&m_mutex, QDeadlineTimer(
                                          qMax<qint64>(1, nextPoll - clock.elapsed())));
        }
    } catch (const std::exception &error) {
        emit failed(QString::fromUtf8(error.what()));
    }
}
QVariant LibraryModel::data(const QModelIndex &index, int role) const {
    if (!index.isValid() || index.row() < 0 || index.row() >= m_rows.size())
        return {};
    const auto item = row(index.row());
    if (role == Qt::UserRole + 1)
        return item["id"].toString(item["path"].toString());
    if (role == Qt::UserRole + 2)
        return item["path"].toString();
    if (role != Qt::DisplayRole)
        return {};
    switch (index.column()) {
    case 0:
        return index.row() + 1;
    case 1:
        return item["name"].toString();
    case 2:
        return item["bpm"].isDouble() ? QString::number(item["bpm"].toDouble(), 'f', 1)
                                      : QStringLiteral("—");
    case 3: {
        const auto duration = item["duration"].toDouble();
        return QString::number(static_cast<int>(duration) / 60) + ":" +
               QString::number(static_cast<int>(duration) % 60).rightJustified(2, '0');
    }
    case 4:
        return item["note"].toString();
    case 5:
        return item["error"].isNull() ? item["status"].toString()
                                      : item["error"].toString();
    default:
        return {};
    }
}
QHash<int, QByteArray> LibraryModel::roleNames() const {
    return {{Qt::DisplayRole, "display"},
            {Qt::UserRole + 1, "entryId"},
            {Qt::UserRole + 2, "filePath"}};
}
void LibraryModel::setRows(QJsonArray rows) {
    beginResetModel();
    m_rows = std::move(rows);
    endResetModel();
}
QJsonObject LibraryModel::row(int index) const {
    return index >= 0 && index < m_rows.size() ? m_rows[index].toObject()
                                               : QJsonObject{};
}

ConsoleController::ConsoleController(QJsonObject settings, QJsonObject branding,
                                     QString endpoint, QString root, QObject *parent)
    : QObject(parent), m_settings(std::move(settings)), m_branding(std::move(branding)),
      m_root(std::move(root)), m_library(this),
      m_worker(m_settings, std::move(endpoint), this) {
    if (s_instance)
        throw ProtocolError("Solo se permite una consola por proceso");
    s_instance = this;
    m_settingsView = m_settings.toVariantMap();
    m_brandingView = m_branding.toVariantMap();
    connect(&m_worker, &ClientWorker::reply, this, &ConsoleController::handle);
    connect(&m_worker, &ClientWorker::stateAvailable, this, [this]() {
        const auto latest = m_worker.takeLatestState();
        if (!latest.isEmpty() && m_connected)
            handle("state", latest);
    });
    connect(&m_worker, &ClientWorker::failed, this, [this](const QString &error) {
        m_error = error;
        qWarning().noquote() << "IPC:" << error;
        m_connected = false;
        m_state = {};
        m_stateView.clear();
        m_waves = {};
        m_gestures.clear();
        m_activeGestures.clear();
        emit stateChanged();
        emit wavesChanged();
    });
}
ConsoleController::~ConsoleController() {
    m_worker.stop();
    m_worker.wait();
    s_instance = nullptr;
}
void ConsoleController::start() {
    m_worker.start();
}
QString ConsoleController::asset(const QString &relative) const {
    return QUrl::fromLocalFile(QDir(m_root).absoluteFilePath(relative)).toString();
}
bool ConsoleController::submit(QString tag, QJsonObject payload) {
    if (!m_connected || !m_worker.enqueue({std::move(tag), std::move(payload)})) {
        m_error = "Sin conexión o cola saturada; conexión retirada para liberar gestos";
        qWarning().noquote() << m_error;
        m_connected = false;
        m_state = {};
        m_stateView.clear();
        m_waves = {};
        m_gestures.clear();
        m_activeGestures.clear();
        m_worker.stop();
        emit stateChanged();
        emit wavesChanged();
        return false;
    }
    return true;
}
QJsonObject ConsoleController::track(const QString &deck) const {
    const auto state = m_state["decks"].toObject()[deck].toObject();
    return {{"deck", deck},
            {"track_id", state["track_id"]},
            {"generation", state["generation"]}};
}
void ConsoleController::command(const QVariantMap &payload) {
    submit("command", QJsonObject::fromVariantMap(payload));
}
void ConsoleController::transport(const QString &deck, const QString &operation,
                                  double seconds) {
    auto request = track(deck);
    request["action"] = "transport";
    request["operation"] = operation;
    if (operation == "seek")
        request["seconds"] = seconds;
    submit("command", request);
}
void ConsoleController::setControl(const QString &deck, const QString &control,
                                   double value) {
    if (!std::isfinite(value))
        return;
    submit("command", {{"action", "set_control"},
                       {"deck", deck},
                       {"control", control},
                       {"value", value}});
}
void ConsoleController::setCrossfade(double value) {
    if (!std::isfinite(value))
        return;
    submit("command",
           {{"action", "mixer"}, {"control", "crossfade"}, {"value", value}});
}
void ConsoleController::syncDeck(const QString &deck) {
    submit("command", {{"action", "sync"}, {"deck", deck}});
}
void ConsoleController::loadFile(const QString &deck, const QUrl &path) {
    if (!path.isLocalFile())
        return;
    submit("command", {{"action", "load_track"},
                       {"deck", deck},
                       {"path", QDir::toNativeSeparators(path.toLocalFile())}});
}
void ConsoleController::queryLibrary(const QString &scope, const QString &text,
                                     int offset) {
    m_query = {{"scope", scope}, {"text", text}, {"offset", offset}};
    if (!m_connected || m_queryPending)
        return;
    auto request = m_query;
    request["action"] = "library_query";
    m_querySent = m_query;
    m_queryPending = submit("library", request);
}
void ConsoleController::loadRow(int row, const QString &deck) {
    const auto item = m_library.row(row);
    if (item.isEmpty())
        return;
    const QString scope = m_querySent["scope"].toString() == "mix" ? "mix" : "collection";
    const auto key = scope == "mix" ? item["id"].toString() : item["path"].toString();
    if (!key.isEmpty())
        submit("command",
               {{"action", "navigation"},
                {"operation", "select"},
                {"scope", scope},
                {"key", key}});
    submit("command",
           {{"action", "load_track"}, {"deck", deck}, {"path", item["path"]}});
}
void ConsoleController::mixRow(int row, const QString &operation, int destination) {
    const auto item = m_library.row(row);
    if (item.isEmpty())
        return;
    QJsonObject request{{"action", "library"},
                        {"operation", operation},
                        {"mix_revision", m_page["mix_revision"]}};
    if (operation == "mix_add")
        request["paths"] = QJsonArray{item["path"]};
    else {
        request["ids"] = QJsonArray{item["id"]};
        if (operation == "mix_move")
            request["destination"] = destination;
    }
    submit("command", request);
}
void ConsoleController::gesturePress(const QString &key, QJsonObject begin,
                                     QJsonObject release) {
    if (m_activeGestures.contains(key))
        return;
    const auto id = key + ":" + QUuid::createUuid().toString(QUuid::Id128);
    m_activeGestures[key] = id;
    m_gestures.insert(id, Gesture{begin, release, {}, true, 0});
    submit("gesture:" + id, begin);
}
void ConsoleController::gestureRelease(const QString &key) {
    const auto id = m_activeGestures.take(key);
    auto found = m_gestures.find(id);
    if (found == m_gestures.end())
        return;
    found->held = false;
    finishGesture(id);
}
void ConsoleController::finishGesture(const QString &id) {
    auto found = m_gestures.find(id);
    if (found == m_gestures.end() || found->held)
        return;
    if (!found->token.isEmpty()) {
        auto release = found->release;
        release["gesture_id"] = found->token;
        m_gestures.erase(found);
        submit("command", release);
    }
}
void ConsoleController::pad(const QString &deck, int slot, bool pressed, bool clear) {
    const auto key = "pad:" + deck + ":" + QString::number(slot);
    if (!pressed) {
        gestureRelease(key);
        return;
    }
    auto begin = track(deck);
    const auto bank =
        m_state["decks"].toObject()[deck].toObject()["performance"].toObject()["bank"].toString();
    if (bank != "sampler" && (begin["track_id"].toString().isEmpty()
                              || begin["generation"].toDouble() <= 0)) {
        return;
    }
    begin["action"] = "performance";
    begin["operation"] = "pad_press";
    begin["slot"] = slot;
    begin["clear"] = clear;
    begin["bank"] = bank;
    gesturePress(key, begin,
                 {{"action", "performance"},
                  {"operation", "pad_release"},
                  {"deck", deck},
                  {"slot", slot}});
}
void ConsoleController::fxButton(int slot, bool pressed) {
    const auto key = "fx:" + QString::number(slot);
    if (!pressed) {
        gestureRelease(key);
        return;
    }
    gesturePress(
        key,
        {{"action", "fx"}, {"operation", "button"}, {"slot", slot}, {"pressed", true}},
        {{"action", "fx"},
         {"operation", "button"},
         {"slot", slot},
         {"pressed", false}});
}
void ConsoleController::jog(const QString &deck, const QString &phase, double turns,
                            bool platter) {
    const auto key = "jog:" + deck;
    if (phase == "release") {
        gestureRelease(key);
        return;
    }
    if (phase == "begin") {
        const auto gestureId =
            key + ":" + QUuid::createUuid().toString(QUuid::Id128);
        auto begin = track(deck);
        begin["action"] = "performance";
        begin["operation"] = "jog_begin";
        begin["platter"] = platter;
        begin["gesture_id"] = gestureId;
        m_activeGestures[key] = gestureId;
        m_gestures.insert(gestureId, Gesture{begin,
                                             {{"action", "performance"},
                                              {"operation", "jog_release"},
                                              {"deck", deck}},
                                             gestureId, true, 0});
        submit("gesture:" + gestureId, begin);
    } else if (phase == "move" && std::isfinite(turns)) {
        auto found = m_gestures.find(m_activeGestures.value(key));
        if (found == m_gestures.end() || !found->held)
            return;
        if (found->token.isEmpty()) {
            found->turns += turns;
            return;
        }
        auto move = found->begin;
        move.remove("platter");
        move["operation"] = "jog_move";
        move["turns"] = turns;
        move["gesture_id"] = found->token;
        submit("command", move);
    }
}
void ConsoleController::releaseGestures() {
    const auto keys = m_activeGestures.keys();
    for (const auto &key : keys)
        gestureRelease(key);
}
void ConsoleController::dismissError() {
    m_error.clear();
    emit stateChanged();
}
QString ConsoleController::rowId(int row) const {
    const auto item = m_library.row(row);
    return item["id"].toString(item["path"].toString());
}
QVariantList ConsoleController::drives() const {
    QVariantList items;
    for (const auto &drive : QDir::drives())
        items.append(QDir::toNativeSeparators(drive.absolutePath()));
    return items;
}
QVariantList ConsoleController::listFolders(const QString &path) const {
    QVariantList items;
    QDir dir(path);
    if (!dir.exists())
        return items;
    const auto entries =
        dir.entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name);
    for (const auto &entry : entries)
        items.append(QDir::toNativeSeparators(entry.absoluteFilePath()));
    return items;
}
bool ConsoleController::isDir(const QString &path) const {
    return QDir(path).exists();
}
void ConsoleController::requestNavList(const QString &scope, int offset) {
    QJsonObject request{{"action", "library_query"},
                        {"scope", scope},
                        {"text", ""},
                        {"offset", offset}};
    const QString tag = "navlist:" + scope + ":" + QString::number(offset);
    const bool sent = submit(tag, request);
    if (scope == "mix")
        m_navMixPending = sent;
    else
        m_navCollectPending = sent;
}
void ConsoleController::publishNavigation() {
    if (!m_navCollectionReady || !m_navMixReady)
        return;
    const auto scope = m_querySent["scope"].toString();
    const QString active = scope == "mix" ? "mix" : "collection";
    submit("command",
           {{"action", "navigation"},
            {"operation", "publish"},
            {"collection", m_navCollectionFull},
            {"mix", m_navMixFull},
            {"active", active}});
}
void ConsoleController::handle(QString tag, QJsonObject response) {
    emit observedReply(tag, response);
    const auto payload = response["payload"].toObject();
    if (response["kind"] == "error") {
        const auto code = payload["code"].toString();
        if (code != "stale_track")
            m_error = code + ": " + payload["message"].toString();
        qWarning().noquote() << tag
                             << QJsonDocument(response).toJson(QJsonDocument::Compact);
        if (tag.startsWith("gesture:")) {
            const auto id = tag.mid(8);
            m_gestures.remove(id);
            for (auto it = m_activeGestures.begin(); it != m_activeGestures.end();) {
                if (it.value() == id)
                    it = m_activeGestures.erase(it);
                else
                    ++it;
            }
        }
        if (tag == "library")
            m_queryPending = false;
        if (tag.startsWith("navlist:")) {
            const auto parts = tag.split(':');
            if (parts.size() == 3) {
                if (parts[1] == "mix")
                    m_navMixPending = false;
                else
                    m_navCollectPending = false;
            }
        }
        emit stateChanged();
        return;
    }
    if (tag == "hello") {
        m_hello = payload;
        m_connected = true;
        emit stateChanged();
    } else if (tag == "state") {
        const QJsonValue oldRevision =
            m_state.value("library").toObject().value("revision");
        m_state = payload;
        m_stateView = payload.toVariantMap();
        emit stateChanged();
        for (const auto &deck : {QStringLiteral("A"), QStringLiteral("B")}) {
            const auto identity = track(deck);
            const auto id = identity["track_id"].toString();
            if (m_waveTracks.value(deck) != id) {
                m_waveTracks[deck] = id;
                m_waves.remove(deck);
                emit wavesChanged();
                if (!id.isEmpty()) {
                    auto request = identity;
                    request["action"] = "get_waveform";
                    submit("wave:" + deck, request);
                }
            }
        }
        const double revision = payload["library"].toObject()["revision"].toDouble();
        if (m_page.isEmpty() || oldRevision != payload["library"].toObject()["revision"]) {
            if (m_navRevision != revision) {
                m_navRevision = revision;
                m_navCollectionFull = {};
                m_navMixFull = {};
                m_navCollectionReady = false;
                m_navMixReady = false;
                m_navCollectPending = false;
                m_navMixPending = false;
                requestNavList("collection", 0);
                requestNavList("mix", 0);
            }
            queryLibrary(m_query["scope"].toString(), m_query["text"].toString(),
                         m_query["offset"].toInt());
        }
        const auto nav = payload["navigation"].toObject();
        const double navRevision = nav["revision"].toDouble();
        if (navRevision != m_navSeenRevision) {
            m_navSeenRevision = navRevision;
            const QString active = nav["active"].toString("collection");
            const QString key = active == "mix"
                                    ? nav["mix_selected"].toString()
                                    : nav["collection_selected"].toString();
            if (!key.isEmpty()) {
                bool inPage = false;
                for (int i = 0; i < m_library.rowCount(); ++i) {
                    if (rowId(i) == key) {
                        inPage = true;
                        break;
                    }
                }
                if (!inPage) {
                    const auto &list = active == "mix" ? m_navMixFull : m_navCollectionFull;
                    int index = -1;
                    for (int i = 0; i < list.size(); ++i) {
                        if (list[i].toString() == key) {
                            index = i;
                            break;
                        }
                    }
                    if (index >= 0) {
                        const int pageSize = m_settings["library"]
                                                 .toObject()["query_page_size"]
                                                 .toInt(64);
                        const int pageOffset = (index / pageSize) * pageSize;
                        queryLibrary(active, "", pageOffset);
                    }
                }
            }
        }
    } else if (tag == "library") {
        m_queryPending = false;
        if (m_querySent != m_query ||
            payload["revision"].toDouble() <
                m_state["library"].toObject()["revision"].toDouble()) {
            queryLibrary(m_query["scope"].toString(), m_query["text"].toString(),
                         m_query["offset"].toInt());
            return;
        }
        m_page = payload;
        m_library.setRows(payload["rows"].toArray());
        if (m_navCollectionReady && m_navMixReady)
            publishNavigation();
        emit pageChanged();
    } else if (tag.startsWith("navlist:")) {
        const auto parts = tag.split(':');
        if (parts.size() == 3) {
            const auto scope = parts[1];
            const int offset = parts[2].toInt();
            if (scope == "mix")
                m_navMixPending = false;
            else
                m_navCollectPending = false;
            if (payload["revision"].toDouble() != m_navRevision)
                return;
            auto &list = scope == "mix" ? m_navMixFull : m_navCollectionFull;
            auto &ready = scope == "mix" ? m_navMixReady : m_navCollectionReady;
            if (offset == 0)
                list = {};
            const auto rows = payload["rows"].toArray();
            for (const auto &row : rows) {
                const auto item = row.toObject();
                const auto key = scope == "mix" ? item["id"].toString()
                                                : item["path"].toString();
                if (!key.isEmpty())
                    list.append(key);
            }
            const int next = payload["next_offset"].toInt();
            const int total = payload["total"].toInt();
            if (next < total)
                requestNavList(scope, next);
            else {
                ready = true;
                publishNavigation();
            }
        }
    } else if (tag.startsWith("wave:")) {
        const auto deck = tag.mid(5);
        if (payload["track_id"] == track(deck)["track_id"] &&
            payload["generation"] == track(deck)["generation"]) {
            m_waves[deck] = payload["values"];
            emit wavesChanged();
        }
    } else if (tag.startsWith("gesture:")) {
        const auto key = tag.mid(8);
        auto found = m_gestures.find(key);
        if (found == m_gestures.end())
            return;
        const auto token = payload["gesture_id"].toString();
        if (token.isEmpty()) {
            m_gestures.erase(found);
            for (auto it = m_activeGestures.begin(); it != m_activeGestures.end();) {
                if (it.value() == key)
                    it = m_activeGestures.erase(it);
                else
                    ++it;
            }
            return;
        }
        found->token = token;
        if (key.startsWith("jog:") && found->turns != 0) {
            auto move = found->begin;
            move.remove("platter");
            move["operation"] = "jog_move";
            move["turns"] = found->turns;
            move["gesture_id"] = token;
            found->turns = 0;
            if (!submit("command", move))
                return;
        }
        if (!found->held)
            finishGesture(key);
    }
}
} // namespace pilldj
