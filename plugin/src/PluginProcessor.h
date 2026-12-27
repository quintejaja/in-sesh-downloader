// Procesador del plugin. No toca el audio del proyecto: es un generador que solo suena con la
// preescucha. Guarda los temas de la sesión y habla con el motor. Siempre WAV 24 bits; lo único que se elige es la carpeta.
#pragma once

#include "CoverCache.h"
#include "EngineClient.h"
#include "Preview.h"
#include "Protocol.h"

#include <juce_audio_processors/juce_audio_processors.h>

#include <set>

namespace dl
{
struct TrackRow
{
    enum class Status { idle, queued, working, done, failed, cancelled };

    TrackInfo info;
    Status status = Status::idle;
    juce::String stage;    // search | download | convert | tag
    float percent = -1.0f; // -1 = sin porcentaje
    juce::String message;  // error, tal como lo manda el motor
    juce::String path;     // archivo listo (o el que ya existía)
    juce::String link;     // texto pegado del que salió (para reintentar)
    juce::String job;      // trabajo del motor que lo está bajando

    bool isBusy() const { return status == Status::queued || status == Status::working; }
    bool isReady() const { return status == Status::done && juce::File (path).existsAsFile(); }
};

class DownloaderProcessor : public juce::AudioProcessor,
                            public juce::ChangeBroadcaster,
                            private EngineClient::Listener
{
public:
    DownloaderProcessor();
    ~DownloaderProcessor() override;

    // ---- AudioProcessor -----------------------------------------------------------------
    void prepareToPlay (double sampleRate, int samplesPerBlock) override;
    void releaseResources() override;
    bool isBusesLayoutSupported (const BusesLayout&) const override;
    void processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;
    using AudioProcessor::processBlock;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

    const juce::String getName() const override { return "in-sesh-downloader"; }
    bool acceptsMidi() const override { return false; }
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 0.0; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram (int) override {}
    const juce::String getProgramName (int) override { return {}; }
    void changeProgramName (int, const juce::String&) override {}

    void getStateInformation (juce::MemoryBlock& destData) override;
    void setStateInformation (const void* data, int sizeInBytes) override;

    // ---- Sesión (hilo de mensajes) -----------------------------------------------------
    EngineClient& getEngine() { return engine; }
    Preview& getPreview() { return preview; }
    CoverCache& getCovers() { return covers; }

    std::vector<TrackRow>& getTracks() { return tracks; }

    bool isDownloading() const { return ! myJobs.empty(); }
    juce::String getStatusText() const { return status; }
    bool statusIsError() const { return statusError; }

    // Lee los links del texto y baja todo. Si el motor no está listo, espera y lo hace después.
    void addLinks (const juce::String& pastedText);
    void retry (int row);
    void cancelDownloads();
    void removeTracks (const juce::SparseSet<int>& rows);

    juce::File getDownloadFolder(); // la elegida; si no hay, la del motor
    void setDownloadFolder (const juce::File& dir);

private:
    void engineStateChanged (EngineClient::State, const juce::String& message) override;
    void engineEvent (const juce::var& event) override;

    TrackRow* findTrack (const juce::String& key);
    void resolve (const juce::String& text, const juce::String& onlyKey = {});
    void download (const juce::StringArray& keys);
    void runWaitingLinks();
    void jobFinished (const juce::var& event);
    bool updateEngineIfUseful();
    void updateFinished (bool ok);
    int downloadSampleRate() const; // 0 = original
    void setStatus (const juce::String& text, bool isError = false);

    EngineClient engine;
    Preview preview;
    CoverCache covers;

    std::vector<TrackRow> tracks;
    std::set<juce::String> myJobs;
    juce::StringArray waitingLinks; // pegados mientras el motor arranca o se actualiza
    int resolving = 0;
    // Actualización automática de yt-dlp cuando falla una descarga (una vez por día como mucho).
    std::unique_ptr<juce::PropertiesFile> prefs; // guarda cuándo fue la última, y la carpeta elegida
    juce::String engineFolder;                   // la que usa el motor si no se eligió ninguna
    bool updating = false;
    juce::String updateJob;
    juce::StringArray retryAfterUpdate;
    juce::String status;
    bool statusError = false;
    std::atomic<double> projectRate { 0.0 };

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (DownloaderProcessor)
};
} // namespace dl
