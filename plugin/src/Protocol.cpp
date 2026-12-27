#include "Protocol.h"

namespace dl
{
Service serviceFromString (const juce::String& s)
{
    if (s == "spotify")
        return Service::spotify;
    if (s == "youtube")
        return Service::youtube;
    if (s == "soundcloud")
        return Service::soundcloud;
    return Service::unknown;
}

juce::String serviceName (Service s)
{
    switch (s)
    {
        case Service::spotify:    return "Spotify";
        case Service::youtube:    return "YouTube";
        case Service::soundcloud: return "SoundCloud";
        case Service::unknown:    break;
    }
    return "?";
}

static juce::StringArray toStringArray (const juce::var& v)
{
    juce::StringArray out;
    if (auto* arr = v.getArray())
        for (auto& item : *arr)
            out.add (item.toString());
    return out;
}

TrackInfo TrackInfo::fromVar (const juce::var& v)
{
    TrackInfo t;
    t.key = v["key"].toString();
    t.service = serviceFromString (v["service"].toString());
    t.title = v["title"].toString();
    t.artists = toStringArray (v["artists"]);
    t.album = v["album"].toString();
    t.year = v["year"].toString();
    t.trackNo = (int) v["track_no"];
    t.durationS = (int) v["duration_s"];
    t.coverUrl = v["cover_url"].toString();
    t.source = v["source"].toString();
    return t;
}

juce::String toJsonLine (const juce::var& v)
{
    return juce::JSON::toString (v, true); // todo en una línea
}

juce::var makeObject (std::initializer_list<std::pair<juce::Identifier, juce::var>> fields)
{
    auto* obj = new juce::DynamicObject();
    for (auto& [name, value] : fields)
        obj->setProperty (name, value);
    return juce::var (obj);
}

juce::String formatDuration (int seconds)
{
    if (seconds <= 0)
        return {};
    return juce::String (seconds / 60) + ":" + juce::String (seconds % 60).paddedLeft ('0', 2);
}
} // namespace dl
