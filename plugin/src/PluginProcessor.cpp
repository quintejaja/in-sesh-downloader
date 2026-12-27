#include "PluginProcessor.h"
#include "PluginEditor.h"

namespace dl
{
namespace
{
juce::String plural (int n, const char* one, const char* many)
{
    return juce::String (n) + " " + juce::String::fromUTF8 (n == 1 ? one : many);
}

constexpr juce::int64 updateIntervalMs = 24 * 60 * 60 * 1000;

juce::PropertiesFile::Options prefsOptions()
{
    juce::PropertiesFile::Options o;
    o.applicationName = "plugin";
    o.folderName = "in-sesh-downloader";
    o.filenameSuffix = ".settings";
    o.osxLibrarySubFolder = "Application Support";
    return o;
}
} // namespace

DownloaderProcessor::DownloaderProcessor()
    : AudioProcessor (BusesProperties().withOutput ("Output", juce::AudioChannelSet::stereo(), true)),
      prefs (std::make_unique<juce::PropertiesFile> (prefsOptions()))
{
    engine.addListener (this);
    status = engine.getStateMessage();
}

DownloaderProcessor::~DownloaderProcessor()
{
    engine.removeListener (this);
}

// ---- audio ---------------------------------------------------------------------------------

void DownloaderProcessor::prepareToPlay (double sampleRate, int samplesPerBlock)
{
    projectRate = sampleRate;
    preview.prepare (sampleRate, samplesPerBlock);
}

void DownloaderProcessor::releaseResources()
{
    preview.release();
}

bool DownloaderProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
{
    const auto& out = layouts.getMainOutputChannelSet();
    return out == juce::AudioChannelSet::stereo() || out == juce::AudioChannelSet::mono();
}

void DownloaderProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midi)
{
    juce::ScopedNoDenormals noDenormals;
    midi.clear();
    buffer.clear();
    preview.render (buffer); // nada bloqueante: el archivo ya está leído en otro hilo
}

juce::AudioProcessorEditor* DownloaderProcessor::createEditor()
{
    return new DownloaderEditor (*this);
}

// ---- estado del proyecto -------------------------------------------------------------------
// La lista es de la sesión: no se guarda con el proyecto (los clips ya apuntan a sus archivos).

void DownloaderProcessor::getStateInformation (juce::MemoryBlock& destData)
{
    juce::MemoryOutputStream out (destData, false);
    out.writeString (toJsonLine (makeObject ({ { "version", 2 } })));
}

void DownloaderProcessor::setStateInformation (const void*, int) {}

// ---- motor ---------------------------------------------------------------------------------

void DownloaderProcessor::engineStateChanged (EngineClient::State state, const juce::String& message)
{
    if (state == EngineClient::State::connected)
    {
        setStatus (tracks.empty() ? juce::String ("Listo.") : juce::String());
        const auto keys = retryAfterUpdate;
        retryAfterUpdate.clear();
        updating = false;
        for (auto& key : keys)
            if (auto* t = findTrack (key))
                resolve (t->link, key); // el motor nuevo no conoce los temas de antes
        runWaitingLinks();
        engine.request ("settings_get", {}, [this] (const juce::var& reply) {
            if (EngineClient::isOk (reply))
                engineFolder = reply["settings"]["out_dir"].toString();
        });
        return;
    }

    // Se cayó o todavía no arrancó: lo que estaba bajando no va a terminar.
    myJobs.clear();
    updateJob = {};
    for (auto& t : tracks)
        if (t.isBusy())
        {
            t.status = TrackRow::Status::failed;
            t.message = juce::String::fromUTF8 ("Se cortó la conexión con el motor");
        }
    if (state == EngineClient::State::failed)
        updating = false;
    setStatus (message, state == EngineClient::State::failed);
}

int DownloaderProcessor::downloadSampleRate() const
{
    if (wrapperType == wrapperType_Standalone)
        return 0; // sin proyecto: el original
    // El motor acepta 44100/48000/88200/96000; otro rate de proyecto → original.
    const int rate = juce::roundToInt (projectRate.load());
    return (rate == 44100 || rate == 48000 || rate == 88200 || rate == 96000) ? rate : 0;
}

void DownloaderProcessor::addLinks (const juce::String& pastedText)
{
    const auto text = pastedText.trim();
    if (text.isEmpty() || text.length() > 100000)
    {
        setStatus (juce::String::fromUTF8 ("Primero copiá un link de Spotify, YouTube o SoundCloud."), true);
        return;
    }
    if (updating || engine.getState() != EngineClient::State::connected)
    {
        waitingLinks.addIfNotAlreadyThere (text);
        if (engine.getState() != EngineClient::State::failed)
            setStatus ("Link anotado: empieza apenas el motor esté listo.");
        return;
    }
    resolve (text);
}

void DownloaderProcessor::runWaitingLinks()
{
    const auto links = waitingLinks;
    waitingLinks.clear();
    for (auto& text : links)
        resolve (text);
}

void DownloaderProcessor::resolve (const juce::String& text, const juce::String& onlyKey)
{
    ++resolving;
    setStatus ("Leyendo el link...");
    engine.request ("resolve", makeObject ({ { "links", juce::Array<juce::var> { text } } }),
                    [this, text, onlyKey] (const juce::var& reply) {
                        --resolving;
                        if (! EngineClient::isOk (reply))
                        {
                            setStatus (EngineClient::errorMessage (reply), true);
                            return;
                        }
                        juce::StringArray keys;
                        std::vector<TrackRow> fresh;
                        if (auto* arr = reply["tracks"].getArray())
                            for (auto& v : *arr)
                            {
                                auto info = TrackInfo::fromVar (v);
                                if (onlyKey.isNotEmpty() && info.key != onlyKey)
                                    continue;
                                if (auto* t = findTrack (info.key))
                                {
                                    if (! t->isBusy() && ! t->isReady())
                                        keys.add (info.key);
                                    continue;
                                }
                                if (onlyKey.isNotEmpty())
                                    continue; // lo sacaron de la lista mientras tanto
                                TrackRow row;
                                row.info = info;
                                row.link = text;
                                fresh.push_back (row);
                                keys.add (info.key);
                            }
                        tracks.insert (tracks.begin(), fresh.begin(), fresh.end()); // lo último, arriba

                        if (keys.isEmpty())
                            setStatus (juce::String::fromUTF8 ("Eso ya está en la lista."));
                        else
                            download (keys);
                        if (auto* warns = reply["warnings"].getArray(); warns != nullptr && ! warns->isEmpty())
                            setStatus (warns->getFirst().toString(), true);
                    });
}

void DownloaderProcessor::download (const juce::StringArray& keys)
{
    juce::Array<juce::var> list;
    for (auto& key : keys)
        if (auto* t = findTrack (key))
        {
            list.add (key);
            t->status = TrackRow::Status::queued;
            t->percent = -1.0f;
            t->message = {};
            t->job = {};
        }
    if (list.isEmpty())
        return;

    prefs->reload(); // otra instancia del plugin la pudo cambiar
    const auto folder = prefs->getValue ("download_folder");
    if (folder.isNotEmpty() && ! juce::File (folder).createDirectory())
    {
        const auto message = juce::String::fromUTF8 ("No encuentro la carpeta de descarga. Elegí otra con el botón de arriba.");
        for (auto& key : keys)
            if (auto* t = findTrack (key))
            {
                t->status = TrackRow::Status::failed;
                t->message = message;
            }
        setStatus (message, true);
        return;
    }

    const int rate = downloadSampleRate();
    setStatus ("Bajando " + plural (list.size(), "tema...", "temas..."));
    engine.request ("download",
                    makeObject ({ { "tracks", list },
                                  { "format", "wav" },
                                  { "bits", 24 },
                                  { "out_dir", folder.isNotEmpty() ? juce::var (folder) : juce::var() },
                                  { "sample_rate", rate > 0 ? juce::var (rate) : juce::var() } }),
                    [this, keys] (const juce::var& reply) {
                        const bool ok = EngineClient::isOk (reply);
                        const auto job = reply["job"].toString();
                        if (ok)
                            myJobs.insert (job);
                        for (auto& key : keys)
                            if (auto* t = findTrack (key))
                            {
                                t->job = job;
                                if (! ok)
                                {
                                    t->status = TrackRow::Status::failed;
                                    t->message = EngineClient::errorMessage (reply);
                                }
                            }
                        if (ok)
                            sendChangeMessage();
                        else
                            setStatus (EngineClient::errorMessage (reply), true);
                    });
}

void DownloaderProcessor::retry (int row)
{
    if (row < 0 || row >= (int) tracks.size() || updating
        || engine.getState() != EngineClient::State::connected)
        return;
    auto& t = tracks[(size_t) row];
    if (t.isBusy() || t.isReady())
        return;
    t.message = "Reintentando...";
    resolve (t.link, t.info.key);
}

void DownloaderProcessor::cancelDownloads()
{
    for (auto& job : myJobs)
        engine.request ("cancel", makeObject ({ { "job", job } }));
    setStatus ("Cancelando...");
}

void DownloaderProcessor::removeTracks (const juce::SparseSet<int>& rows)
{
    for (int i = (int) tracks.size(); --i >= 0;)
        if (const auto& t = tracks[(size_t) i]; rows.contains (i) && ! t.isBusy())
        {
            if (t.path.isNotEmpty() && preview.currentFile() == juce::File (t.path))
                preview.stop();
            tracks.erase (tracks.begin() + i);
        }
    sendChangeMessage();
}

juce::File DownloaderProcessor::getDownloadFolder()
{
    prefs->reload();
    const auto folder = prefs->getValue ("download_folder", engineFolder);
    return folder.isNotEmpty() ? juce::File (folder) : juce::File();
}

void DownloaderProcessor::setDownloadFolder (const juce::File& dir)
{
    if (! dir.isDirectory() || ! dir.hasWriteAccess())
    {
        setStatus (juce::String::fromUTF8 ("No puedo guardar en esa carpeta. Elegí otra."), true);
        return;
    }
    prefs->reload();
    prefs->setValue ("download_folder", dir.getFullPathName());
    if (prefs->saveIfNeeded())
        setStatus ("Las descargas nuevas van a " + dir.getFullPathName());
    else
        setStatus (juce::String::fromUTF8 ("No pude guardar el cambio de carpeta."), true);
}

bool DownloaderProcessor::updateEngineIfUseful()
{
    // Lo más común cuando falla una descarga es que YouTube cambió algo y yt-dlp quedó viejo.
    prefs->reload();
    const auto last = prefs->getValue ("last_engine_update").getLargeIntValue();
    if (updating || resolving > 0 || ! myJobs.empty()
        || juce::Time::currentTimeMillis() - last < updateIntervalMs)
        return false;

    updating = true;
    engine.request ("update", {}, [this] (const juce::var& reply) {
        if (EngineClient::isOk (reply))
            updateJob = reply["job"].toString();
        else
            updateFinished (false);
    });
    return true;
}

void DownloaderProcessor::updateFinished (bool ok)
{
    updateJob = {};
    if (ok)
    {
        // El motor se reinicia solo; al reconectar se reintenta lo que falló.
        prefs->setValue ("last_engine_update", juce::String (juce::Time::currentTimeMillis()));
        prefs->saveIfNeeded();
        return;
    }
    updating = false;
    retryAfterUpdate.clear();
    setStatus (juce::String::fromUTF8 ("No se pudo bajar. ¿Hay internet?"), true);
    if (engine.getState() == EngineClient::State::connected)
        runWaitingLinks();
}

void DownloaderProcessor::jobFinished (const juce::var& e)
{
    const auto job = e["job"].toString();
    const bool cancelled = (bool) e["cancelled"];
    myJobs.erase (job);

    juce::StringArray failedKeys;
    for (auto& t : tracks)
    {
        if (t.job != job)
            continue;
        if (t.isBusy()) // el motor cortó sin avisar tema por tema
            t.status = cancelled ? TrackRow::Status::cancelled : TrackRow::Status::failed;
        if (t.status == TrackRow::Status::failed)
            failedKeys.add (t.info.key);
    }

    if (cancelled)
        setStatus ("Cancelado.");
    else if (failedKeys.isEmpty())
        setStatus (juce::String::fromUTF8 ("Listo. Arrastralo a FL."));
    else if (updateEngineIfUseful())
    {
        retryAfterUpdate = failedKeys;
        setStatus (juce::String::fromUTF8 ("Algo falló: actualizo el motor y pruebo de nuevo (un minuto)..."));
    }
    else if (auto* t = findTrack (failedKeys[0]); failedKeys.size() == 1 && t != nullptr && t->message.isNotEmpty())
        setStatus (t->message, true); // el motivo, tal como lo manda el motor
    else
        setStatus (plural (failedKeys.size(), "tema no se pudo bajar.", "temas no se pudieron bajar."), true);
}

void DownloaderProcessor::engineEvent (const juce::var& e)
{
    const auto job = e["job"].toString();
    const auto kind = e["event"].toString();
    if (job.isNotEmpty() && job == updateJob)
    {
        if (kind == "job_done")
            updateFinished ((bool) e["restart"]);
        return;
    }
    if (myJobs.count (job) == 0)
        return; // de otra instancia del plugin

    if (kind == "job_done")
    {
        jobFinished (e);
        return;
    }
    auto* t = findTrack (e["track"].toString());
    if (t == nullptr)
        return;
    if (kind == "progress")
    {
        t->status = TrackRow::Status::working;
        t->stage = e["stage"].toString();
        t->percent = e["percent"].isVoid() ? -1.0f : (float) (double) e["percent"];
    }
    else if (kind == "track_done")
    {
        t->status = TrackRow::Status::done;
        t->path = e["path"].toString();
    }
    else if (kind == "track_error")
    {
        t->status = (bool) e["cancelled"] ? TrackRow::Status::cancelled : TrackRow::Status::failed;
        t->message = e["message"].toString();
    }
    sendChangeMessage();
}

TrackRow* DownloaderProcessor::findTrack (const juce::String& key)
{
    for (auto& t : tracks)
        if (t.info.key == key)
            return &t;
    return nullptr;
}

void DownloaderProcessor::setStatus (const juce::String& text, bool isError)
{
    status = text;
    statusError = isError;
    sendChangeMessage();
}
} // namespace dl

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new dl::DownloaderProcessor();
}
