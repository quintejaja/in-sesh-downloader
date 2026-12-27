// Portadas chicas para las filas. Se bajan en un hilo de fondo y se guardan en memoria;
// cuando llega una, avisa (ChangeBroadcaster) para repintar.
#pragma once

#include <juce_gui_basics/juce_gui_basics.h>

#include <map>
#include <set>

namespace dl
{
class CoverCache : public juce::ChangeBroadcaster
{
public:
    CoverCache();
    ~CoverCache() override;

    // Devuelve la portada si ya está; si no, la pide y devuelve una imagen vacía.
    juce::Image get (const juce::String& url);

private:
    juce::ThreadPool pool { juce::ThreadPoolOptions{}.withThreadName ("Downloader covers").withNumberOfThreads (2) };
    std::map<juce::String, juce::Image> images;
    std::set<juce::String> requested;
    std::shared_ptr<std::atomic<bool>> alive = std::make_shared<std::atomic<bool>> (true);
};
} // namespace dl
