#include "CoverCache.h"

namespace dl
{
CoverCache::CoverCache() = default;

CoverCache::~CoverCache()
{
    *alive = false;
    pool.removeAllJobs (true, 3000);
}

juce::Image CoverCache::get (const juce::String& url)
{
    if (url.isEmpty())
        return {};
    if (auto it = images.find (url); it != images.end())
        return it->second;
    if (requested.count (url) > 0)
        return {};
    requested.insert (url);

    auto flag = alive;
    pool.addJob ([this, url, flag] {
        juce::MemoryBlock data;
        juce::URL (url).readEntireBinaryStream (data);
        auto image = juce::ImageFileFormat::loadFrom (data.getData(), data.getSize());
        if (image.isValid())
            image = image.rescaled (96, 96 * image.getHeight() / juce::jmax (1, image.getWidth()),
                                    juce::Graphics::highResamplingQuality);
        juce::MessageManager::callAsync ([this, url, image, flag] {
            if (! *flag)
                return;
            images[url] = image;
            sendChangeMessage();
        });
    });
    return {};
}
} // namespace dl
