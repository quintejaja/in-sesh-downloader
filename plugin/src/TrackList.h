// Temas de la sesión, en barras: portada, título/artista, duración y progreso. Los que están
// listos se arrastran a FL. El botón de la derecha escucha y pausa, o reintenta si
// falló. El tema que se está escuchando muestra una barra para moverse adentro.
#pragma once

#include "PluginProcessor.h"
#include <juce_gui_basics/juce_gui_basics.h>

namespace dl
{
class TrackList : public juce::Component, private juce::ListBoxModel
{
public:
    explicit TrackList (DownloaderProcessor&);
    void refresh();
    void resized() override;
    void paintOverChildren (juce::Graphics&) override;

private:
    int getNumRows() override;
    void paintListBoxItem (int row, juce::Graphics&, int width, int height, bool selected) override;
    juce::Component* refreshComponentForRow (int row, bool selected, juce::Component* existing) override;
    void backgroundClicked (const juce::MouseEvent&) override {}
    juce::var getDragSourceDescription (const juce::SparseSet<int>& rows) override;
    void deleteKeyPressed (int lastRowSelected) override;

    class RowControls;
    bool isLoaded (const TrackRow&) const; // sonando o en pausa
    void buttonClicked (int row);

    DownloaderProcessor& processor;
    juce::ListBox list { "temas", this };
};
} // namespace dl
