#include "Preview.h"

namespace dl
{
Preview::Preview()
{
    formats.registerBasicFormats(); // WAV y FLAC
    readThread.startThread (juce::Thread::Priority::normal);
    transport.addChangeListener (this);
}

Preview::~Preview()
{
    transport.removeChangeListener (this);
    transport.setSource (nullptr);
    readThread.stopThread (2000);
}

void Preview::prepare (double sampleRate, int blockSize)
{
    transport.prepareToPlay (blockSize, sampleRate);
    prepared = true;
}

void Preview::release()
{
    prepared = false;
    transport.releaseResources();
}

void Preview::render (juce::AudioBuffer<float>& buffer)
{
    const bool now = playing;
    const bool before = std::exchange (wasPlaying, now);
    if (! prepared || (! now && ! before))
        return;
    juce::AudioSourceChannelInfo info (&buffer, 0, buffer.getNumSamples());
    transport.getNextAudioBlock (info);
    if (now != before) // entra y sale suave, sin "click"
        buffer.applyGainRamp (0, buffer.getNumSamples(), before ? 1.0f : 0.0f, now ? 1.0f : 0.0f);
}

bool Preview::play (const juce::File& newFile)
{
    if (source != nullptr && newFile == file)
    {
        playing = true;
        sendChangeMessage();
        return true;
    }
    stop();
    auto* reader = formats.createReaderFor (newFile);
    if (reader == nullptr)
        return false;
    auto newSource = std::make_unique<juce::AudioFormatReaderSource> (reader, true);
    // Lee 2 s adelantados en el hilo de fondo; resamplea al rate del proyecto.
    transport.setSource (newSource.get(), (int) reader->sampleRate * 2, &readThread, reader->sampleRate, 2);
    length = (double) reader->lengthInSamples / reader->sampleRate;
    source = std::move (newSource);
    file = newFile;
    transport.setPosition (0.0);
    transport.start();
    playing = true;
    sendChangeMessage();
    return true;
}

void Preview::pause()
{
    playing = false;
    sendChangeMessage();
}

void Preview::seek (double seconds)
{
    if (source != nullptr)
        transport.setPosition (juce::jlimit (0.0, juce::jmax (0.0, length - 0.05), seconds));
}

void Preview::stop()
{
    playing = false;
    transport.setSource (nullptr);
    source.reset();
    file = juce::File();
    length = 0.0;
    sendChangeMessage();
}

void Preview::changeListenerCallback (juce::ChangeBroadcaster*)
{
    if (! transport.isPlaying() && source != nullptr && transport.hasStreamFinished())
        stop();
}
} // namespace dl
