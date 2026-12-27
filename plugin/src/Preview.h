// Preescucha de un archivo bajado. El archivo se lee en un hilo de fondo (buffer adelantado);
// `processBlock` solo copia muestras ya listas.
#pragma once

#include <juce_audio_utils/juce_audio_utils.h>

namespace dl
{
class Preview : public juce::ChangeBroadcaster, private juce::ChangeListener
{
public:
    Preview();
    ~Preview() override;

    void prepare (double sampleRate, int blockSize);
    void release();
    void render (juce::AudioBuffer<float>& buffer); // hilo de audio

    // Hilo de mensajes. `play` sigue desde donde quedó si el archivo ya estaba cargado.
    bool play (const juce::File& file);
    void pause();
    void stop(); // suelta el archivo
    void seek (double seconds);
    double getPosition() const { return transport.getCurrentPosition(); }
    double getLength() const { return length; }
    bool isPlaying() const { return playing; }
    juce::File currentFile() const { return file; }

private:
    void changeListenerCallback (juce::ChangeBroadcaster*) override;

    juce::AudioFormatManager formats;
    juce::TimeSliceThread readThread { "Downloader preview" };
    juce::AudioTransportSource transport;
    std::unique_ptr<juce::AudioFormatReaderSource> source;
    juce::File file;
    double length = 0.0;
    // El transporte queda siempre en marcha y la pausa se hace acá: AudioTransportSource::stop()
    // puede trabar la ventana hasta un segundo si el host no está pidiendo audio.
    std::atomic<bool> playing { false };
    std::atomic<bool> prepared { false };
    bool wasPlaying = false; // solo hilo de audio
};
} // namespace dl
