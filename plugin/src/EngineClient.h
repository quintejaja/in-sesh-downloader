// Conexión con el motor (Python). Lo encuentra por engine.json o lo arranca, se conecta a
// 127.0.0.1 con el token y reconecta solo si se cae. Todo el trabajo de red va en un hilo
// propio; las respuestas y los eventos llegan a la interfaz por el hilo de mensajes.
#pragma once

#include "Protocol.h"
#include <juce_events/juce_events.h>

#include <deque>
#include <functional>
#include <map>
#include <memory>

namespace dl
{
class EngineClient : private juce::Thread, private juce::AsyncUpdater
{
public:
    enum class State
    {
        starting,   // buscando o arrancando el motor
        installing, // primera vez: uv instala Python y las librerías
        connected,
        failed      // no se puede arrancar; `stateMessage` dice por qué
    };

    struct Listener
    {
        virtual ~Listener() = default;
        virtual void engineStateChanged (State, const juce::String& message) = 0;
        virtual void engineEvent (const juce::var& event) = 0;
    };

    // Se llama en el hilo de mensajes con la respuesta entera ({"ok": true, ...} o error).
    using Reply = std::function<void (const juce::var& reply)>;

    EngineClient();
    ~EngineClient() override;

    void addListener (Listener* l) { listeners.add (l); }
    void removeListener (Listener* l) { listeners.remove (l); }

    // Manda un pedido. `fields` es un objeto (makeObject) o void. Si no hay conexión,
    // `onReply` recibe un error enseguida.
    void request (const juce::String& cmd, const juce::var& fields, Reply onReply = nullptr);

    State getState() const;
    juce::String getStateMessage() const;

    // Texto para el usuario de una respuesta con error ("" si salió bien).
    static juce::String errorMessage (const juce::var& reply);
    static bool isOk (const juce::var& reply) { return (bool) reply["ok"]; }

    static juce::File stateDir();      // %LOCALAPPDATA%\in-sesh-downloader
    static juce::File findEngineDir(); // carpeta con pyproject.toml del motor
    static juce::File findUv();

private:
    void run() override;
    void handleAsyncUpdate() override;

    bool connectOnce();
    bool tryConnect (int port, const juce::String& token);
    bool launchAndWait();
    void readLoop();
    bool sendLine (const juce::String& line);
    void handleLine (const juce::String& line);
    void failAllPending (const juce::String& message);
    void setState (State, const juce::String& message);
    void post (std::function<void()> fn);

    std::unique_ptr<juce::StreamingSocket> socket;
    juce::CriticalSection writeLock, pendingLock, queueLock, stateLock;
    std::map<int, Reply> pending;
    std::deque<std::function<void()>> queue;
    std::atomic<int> nextId { 1 };
    State state = State::starting;
    juce::String stateMessage;
    juce::ListenerList<Listener> listeners;
    std::string readBuffer;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (EngineClient)
};
} // namespace dl
