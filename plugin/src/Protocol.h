// Tipos del protocolo plugin <-> motor (docs/PROTOCOLO_MOTOR.md, versión 1).
#pragma once

#include <juce_core/juce_core.h>

namespace dl
{
constexpr int protocolVersion = 1;

enum class Service { spotify, youtube, soundcloud, unknown };

Service serviceFromString (const juce::String& s);
juce::String serviceName (Service s);

// Un tema tal como lo devuelve `resolve`.
struct TrackInfo
{
    juce::String key;
    Service service = Service::unknown;
    juce::String title;
    juce::StringArray artists;
    juce::String album;
    juce::String year;
    int trackNo = 0;
    int durationS = 0;
    juce::String coverUrl;
    juce::String source;

    juce::String artist() const { return artists.joinIntoString (", "); }
    static TrackInfo fromVar (const juce::var& v);
};

// Arma una línea JSON (sin el "\n").
juce::String toJsonLine (const juce::var& v);

// Para armar pedidos: obj ({ { "cmd", "ping" }, ... }).
juce::var makeObject (std::initializer_list<std::pair<juce::Identifier, juce::var>> fields);

juce::String formatDuration (int seconds);
} // namespace dl
