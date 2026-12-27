#include "EngineClient.h"

namespace dl
{
namespace
{
constexpr int connectTimeoutMs = 2000;
constexpr int helloTimeoutMs = 5000;
constexpr int startupTimeoutMs = 30 * 1000;       // motor ya instalado
constexpr int installTimeoutMs = 15 * 60 * 1000;  // primera vez: uv baja Python y librerías

juce::var errorReply (const juce::String& code, const juce::String& message)
{
    return makeObject ({ { "ok", false }, { "error", makeObject ({ { "code", code }, { "message", message } }) } });
}

struct EngineInfo
{
    int port = 0;
    juce::String token;
    int pid = 0;
};

bool readEngineInfo (EngineInfo& info)
{
    auto file = EngineClient::stateDir().getChildFile ("engine.json");
    if (! file.existsAsFile())
        return false;
    auto v = juce::JSON::parse (file.loadFileAsString());
    if ((int) v["protocol"] != protocolVersion)
        return false;
    info.port = (int) v["port"];
    info.token = v["token"].toString();
    info.pid = (int) v["pid"];
    return info.port > 0 && info.token.isNotEmpty();
}

juce::File envFile (const char* name)
{
    auto value = juce::SystemStats::getEnvironmentVariable (name, {});
    return value.isEmpty() ? juce::File() : juce::File (value);
}
} // namespace

EngineClient::EngineClient() : juce::Thread ("Downloader engine")
{
    startThread();
}

EngineClient::~EngineClient()
{
    signalThreadShouldExit();
    stopThread (4000); // el lector revisa la salida cada 200 ms
    cancelPendingUpdate();
    // El motor sigue andando: lo comparten todas las instancias y se cierra solo.
}

juce::File EngineClient::stateDir()
{
    return juce::File::getSpecialLocation (juce::File::windowsLocalAppData).getChildFile ("in-sesh-downloader");
}

juce::File EngineClient::findEngineDir()
{
    juce::Array<juce::File> candidates { envFile ("DOWNLOADER_ENGINE_DIR"), stateDir().getChildFile ("engine") };
#ifdef DOWNLOADER_DEV_ENGINE_DIR
    candidates.add (juce::File (DOWNLOADER_DEV_ENGINE_DIR));
#endif
    for (auto& dir : candidates)
        if (dir != juce::File() && dir.getChildFile ("pyproject.toml").existsAsFile())
            return dir;
    return {};
}

juce::File EngineClient::findUv()
{
    auto home = juce::File::getSpecialLocation (juce::File::userHomeDirectory);
    auto local = juce::File::getSpecialLocation (juce::File::windowsLocalAppData);
    juce::Array<juce::File> candidates { envFile ("DOWNLOADER_UV"),
                                         stateDir().getChildFile ("uv.exe"),
                                         home.getChildFile (".local\\bin\\uv.exe"),
                                         home.getChildFile (".cargo\\bin\\uv.exe"),
                                         local.getChildFile ("Microsoft\\WinGet\\Links\\uv.exe") };
    for (auto& dir : juce::StringArray::fromTokens (juce::SystemStats::getEnvironmentVariable ("PATH", {}), ";", "\""))
        if (dir.isNotEmpty())
            candidates.add (juce::File (dir.trim()).getChildFile ("uv.exe"));
    for (auto& f : candidates)
        if (f != juce::File() && f.existsAsFile())
            return f;
    return {};
}

void EngineClient::request (const juce::String& cmd, const juce::var& fields, Reply onReply)
{
    const int id = nextId++;
    auto* obj = new juce::DynamicObject();
    obj->setProperty ("id", id);
    obj->setProperty ("cmd", cmd);
    if (auto* extra = fields.getDynamicObject())
        for (auto& p : extra->getProperties())
            obj->setProperty (p.name, p.value);

    if (onReply)
    {
        const juce::ScopedLock sl (pendingLock);
        pending[id] = std::move (onReply);
    }

    if (getState() != State::connected || ! sendLine (toJsonLine (juce::var (obj))))
    {
        Reply cb;
        {
            const juce::ScopedLock sl (pendingLock);
            if (auto it = pending.find (id); it != pending.end())
            {
                cb = std::move (it->second);
                pending.erase (it);
            }
        }
        if (cb)
        {
            auto reply = errorReply ("offline", juce::String::fromUTF8 ("El motor no está conectado. Esperá unos segundos y probá de nuevo."));
            post ([cb, reply] { cb (reply); });
        }
    }
}

EngineClient::State EngineClient::getState() const
{
    const juce::ScopedLock sl (stateLock);
    return state;
}

juce::String EngineClient::getStateMessage() const
{
    const juce::ScopedLock sl (stateLock);
    return stateMessage;
}

juce::String EngineClient::errorMessage (const juce::var& reply)
{
    if (isOk (reply))
        return {};
    auto message = reply["error"]["message"].toString();
    return message.isNotEmpty() ? message : juce::String ("Error desconocido del motor");
}

// ---- hilo de red ---------------------------------------------------------------------------

void EngineClient::run()
{
    while (! threadShouldExit())
    {
        if (! connectOnce())
        {
            wait (getState() == State::failed ? 5000 : 1000);
            continue;
        }
        readLoop();
        {
            const juce::ScopedLock sl (writeLock);
            socket.reset();
        }
        failAllPending (juce::String::fromUTF8 ("Se cortó la conexión con el motor"));
        if (! threadShouldExit())
            setState (State::starting, "Reconectando con el motor...");
        wait (500);
    }
}

bool EngineClient::connectOnce()
{
    EngineInfo info;
    if (readEngineInfo (info) && tryConnect (info.port, info.token))
        return true;

    // Que dos instancias del plugin no arranquen dos motores a la vez.
    juce::InterProcessLock launchLock ("InSeshDownloaderEngineLaunch");
    while (! launchLock.enter (200))
        if (threadShouldExit())
            return false;
    const juce::ScopeGuard unlock { [&] { launchLock.exit(); } };

    if (readEngineInfo (info) && tryConnect (info.port, info.token))
        return true;
    return launchAndWait();
}

bool EngineClient::launchAndWait()
{
    auto engineDir = findEngineDir();
    auto uv = findUv();
    if (engineDir == juce::File())
    {
        setState (State::failed, juce::String::fromUTF8 ("No encuentro el motor. Reinstalá in-sesh-downloader."));
        return false;
    }
    if (uv == juce::File())
    {
        setState (State::failed, "No encuentro uv (lo instala el instalador de in-sesh-downloader).");
        return false;
    }

    const bool firstRun = ! engineDir.getChildFile (".venv").isDirectory();
    setState (firstRun ? State::installing : State::starting,
              firstRun ? "Instalando el motor por primera vez (puede tardar unos minutos)..."
                       : "Arrancando el motor...");

    juce::ChildProcess process;
    juce::StringArray args { uv.getFullPathName(), "run", "--project", engineDir.getFullPathName(), "--no-dev",
                             "python", "-m", "spoti_dl", "serve" };
    if (! process.start (args, 0)) // sin pipes: el motor escribe engine.json
    {
        setState (State::failed, "No pude arrancar el motor.");
        return false;
    }

    const auto deadline = juce::Time::getMillisecondCounter() + (firstRun ? installTimeoutMs : startupTimeoutMs);
    while (juce::Time::getMillisecondCounter() < deadline && ! threadShouldExit())
    {
        EngineInfo info;
        if (readEngineInfo (info) && tryConnect (info.port, info.token))
            return true;
        if (! process.isRunning())
        {
            setState (State::failed, juce::String::fromUTF8 ("El motor se cerró al arrancar (código ") + juce::String ((int) process.getExitCode())
                                         + juce::String::fromUTF8 ("). Probá abrir Downloader.cmd una vez para ver el error."));
            return false;
        }
        wait (250);
    }
    if (! threadShouldExit())
        setState (State::failed, juce::String::fromUTF8 ("El motor tardó demasiado en arrancar."));
    return false;
}

bool EngineClient::tryConnect (int port, const juce::String& token)
{
    auto s = std::make_unique<juce::StreamingSocket>();
    if (! s->connect ("127.0.0.1", port, connectTimeoutMs))
        return false;

    auto hello = makeObject ({ { "id", 0 },
                               { "cmd", "hello" },
                               { "token", token },
                               { "client", juce::JUCEApplicationBase::isStandaloneApp() ? "standalone" : "plugin" },
                               { "version", JUCE_APPLICATION_VERSION_STRING } });
    auto line = toJsonLine (hello) + "\n";
    if (s->write (line.toRawUTF8(), (int) line.getNumBytesAsUTF8()) < 0)
        return false;

    // Leer la respuesta del hello (una línea).
    std::string buffer;
    const auto deadline = juce::Time::getMillisecondCounter() + helloTimeoutMs;
    while (buffer.find ('\n') == std::string::npos)
    {
        if (juce::Time::getMillisecondCounter() > deadline || threadShouldExit())
            return false;
        if (s->waitUntilReady (true, 200) == 1)
        {
            char chunk[4096];
            const int n = s->read (chunk, sizeof (chunk), false);
            if (n <= 0)
                return false;
            buffer.append (chunk, (size_t) n);
        }
    }
    const auto end = buffer.find ('\n');
    auto reply = juce::JSON::parse (juce::String::fromUTF8 (buffer.data(), (int) end));
    if (! isOk (reply))
        return false;

    {
        const juce::ScopedLock sl (writeLock);
        socket = std::move (s);
        readBuffer = buffer.substr (end + 1);
    }
    setState (State::connected, "Motor " + reply["engine_version"].toString());
    return true;
}

void EngineClient::readLoop()
{
    // Puede haber quedado algo después del hello.
    for (auto pos = readBuffer.find ('\n'); pos != std::string::npos; pos = readBuffer.find ('\n'))
    {
        handleLine (juce::String::fromUTF8 (readBuffer.data(), (int) pos));
        readBuffer.erase (0, pos + 1);
    }

    char chunk[16384];
    while (! threadShouldExit())
    {
        const int ready = socket->waitUntilReady (true, 200);
        if (ready < 0)
            return;
        if (ready == 0)
            continue;
        const int n = socket->read (chunk, sizeof (chunk), false);
        if (n <= 0)
            return; // el motor cerró la conexión
        readBuffer.append (chunk, (size_t) n);
        for (auto pos = readBuffer.find ('\n'); pos != std::string::npos; pos = readBuffer.find ('\n'))
        {
            handleLine (juce::String::fromUTF8 (readBuffer.data(), (int) pos));
            readBuffer.erase (0, pos + 1);
        }
    }
}

void EngineClient::handleLine (const juce::String& line)
{
    auto msg = juce::JSON::parse (line);
    if (! msg.isObject())
        return;

    if (msg.hasProperty ("id") && ! msg["id"].isVoid())
    {
        Reply cb;
        {
            const juce::ScopedLock sl (pendingLock);
            if (auto it = pending.find ((int) msg["id"]); it != pending.end())
            {
                cb = std::move (it->second);
                pending.erase (it);
            }
        }
        if (cb)
            post ([cb, msg] { cb (msg); });
        return;
    }
    if (msg.hasProperty ("event"))
        post ([this, msg] { listeners.call ([&] (Listener& l) { l.engineEvent (msg); }); });
}

bool EngineClient::sendLine (const juce::String& line)
{
    const juce::ScopedLock sl (writeLock);
    if (socket == nullptr || ! socket->isConnected())
        return false;
    auto data = line + "\n";
    const int size = (int) data.getNumBytesAsUTF8();
    return socket->write (data.toRawUTF8(), size) == size;
}

void EngineClient::failAllPending (const juce::String& message)
{
    std::map<int, Reply> old;
    {
        const juce::ScopedLock sl (pendingLock);
        old.swap (pending);
    }
    auto reply = errorReply ("offline", message);
    for (auto& [id, cb] : old)
        if (cb)
            post ([cb = cb, reply] { cb (reply); });
}

void EngineClient::setState (State newState, const juce::String& message)
{
    {
        const juce::ScopedLock sl (stateLock);
        if (state == newState && stateMessage == message)
            return;
        state = newState;
        stateMessage = message;
    }
    post ([this, newState, message] { listeners.call ([&] (Listener& l) { l.engineStateChanged (newState, message); }); });
}

void EngineClient::post (std::function<void()> fn)
{
    {
        const juce::ScopedLock sl (queueLock);
        queue.push_back (std::move (fn));
    }
    triggerAsyncUpdate();
}

void EngineClient::handleAsyncUpdate()
{
    std::deque<std::function<void()>> todo;
    {
        const juce::ScopedLock sl (queueLock);
        todo.swap (queue);
    }
    for (auto& fn : todo)
        fn();
}
} // namespace dl
