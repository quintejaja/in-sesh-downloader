#include "TrackList.h"
#include "Theme.h"

namespace dl
{
namespace
{
constexpr int cardHeight = 70;
constexpr int coverSize = 52;
constexpr int buttonSize = 38;
constexpr int margin = 14; // a la derecha de la tarjeta

juce::Rectangle<int> buttonArea (int width)
{
    return { width - margin - buttonSize, (cardHeight - buttonSize) / 2, buttonSize, buttonSize };
}

// Lo que queda a la derecha de la portada, sin contar el botón.
juce::Rectangle<int> contentArea (int width, bool withButton)
{
    auto area = juce::Rectangle<int> (0, 0, width, cardHeight).withTrimmedLeft (9 + coverSize + 14);
    return area.withTrimmedRight (margin + (withButton ? buttonSize + margin : 0));
}

// Barra fina de abajo: la descarga, o por dónde va el tema.
juce::Rectangle<int> barArea (juce::Rectangle<int> content)
{
    return content.withTrimmedTop (44).withHeight (8);
}

juce::Rectangle<int> firstLine (juce::Rectangle<int> content)
{
    return content.withTrimmedTop (14).withHeight (24);
}

void drawBar (juce::Graphics& g, juce::Rectangle<float> bar, float filled)
{
    g.setColour (juce::Colours::white.withAlpha (0.1f));
    g.fillRoundedRectangle (bar, 4.0f);
    if (filled > 0.0f)
    {
        g.setColour (theme::text);
        g.fillRoundedRectangle (bar.withWidth (juce::jmax (8.0f, filled)), 4.0f);
    }
}

juce::String timeText (double seconds, double total)
{
    const auto clock = [] (double s) { return juce::String ((int) s / 60) + ":" + juce::String ((int) s % 60).paddedLeft ('0', 2); };
    return clock (seconds) + " / " + clock (total);
}

int textWidth (const juce::Font& f, const juce::String& text)
{
    return juce::GlyphArrangement::getStringWidthInt (f, text) + 4;
}

class RowButton : public juce::Button
{
public:
    RowButton() : juce::Button ({}) { setWantsKeyboardFocus (false); }

    void setIcon (theme::Icon newIcon, const juce::String& name)
    {
        icon = newIcon;
        setTitle (name); // para lectores de pantalla
        repaint();
    }

    void paintButton (juce::Graphics& g, bool over, bool) override
    {
        const auto area = getLocalBounds().toFloat();
        g.setColour (juce::Colours::white.withAlpha (0.05f)); // filo de luz arriba
        g.fillPath (theme::squircle (area, 17.0f));
        g.setColour (over ? theme::buttonOver : theme::button);
        g.fillPath (theme::squircle (area.withTrimmedTop (1.0f), 17.0f));
        theme::drawIcon (g, icon, area, 16.0f, theme::text);
    }

private:
    theme::Icon icon = theme::Icon::play;
};

// Al arrastrarla el tema sigue sonando; salta a la parte elegida al soltar.
class SeekBar : public juce::Slider
{
public:
    static constexpr int grip = 12; // margen para agarrar la bolita en las puntas

    SeekBar() : juce::Slider (juce::Slider::LinearHorizontal, juce::Slider::NoTextBox)
    {
        setTitle ("Parte del tema");
        setWantsKeyboardFocus (false);
        setScrollWheelEnabled (false);
        setChangeNotificationOnlyOnRelease (true);
    }

    void paint (juce::Graphics& g) override
    {
        const auto bar = getLocalBounds().reduced (grip, 0).withSizeKeepingCentre (getWidth() - 2 * grip, 8).toFloat();
        const float amount = getMaximum() > 0.0 ? (float) (getValue() / getMaximum()) : 0.0f;
        drawBar (g, bar, bar.getWidth() * amount);
        const float size = isMouseOverOrDragging() ? 16.0f : 12.0f;
        g.setColour (theme::text);
        g.fillEllipse (juce::Rectangle<float> (size, size).withCentre ({ bar.getX() + bar.getWidth() * amount, bar.getCentreY() }));
    }
};

// Texto de la derecha mientras baja.
juce::String progressText (const TrackRow& t)
{
    if (t.status == TrackRow::Status::queued)
        return "En cola";
    if (t.stage == "download" && t.percent >= 0.0f)
        return juce::String (juce::roundToInt (t.percent)) + "%";
    return t.stage == "search"    ? "Buscando..."
           : t.stage == "convert" ? "Convirtiendo..."
           : t.stage == "tag"     ? "Tags y portada..."
                                  : "Bajando...";
}

// La barra es la descarga; convertir y etiquetar es rápido y va con la barra llena.
float progressAmount (const TrackRow& t)
{
    if (t.stage == "convert" || t.stage == "tag")
        return 1.0f;
    return t.stage == "download" ? juce::jlimit (0.0f, 1.0f, t.percent / 100.0f) : 0.0f;
}
} // namespace

// Botón y barra de una fila. El resto deja pasar el mouse a la lista (elegir y arrastrar a FL).
class TrackList::RowControls : public juce::Component, private juce::Timer
{
public:
    explicit RowControls (TrackList& o) : owner (o)
    {
        setInterceptsMouseClicks (false, true);
        button.onClick = [this] { owner.buttonClicked (row); };
        seek.onValueChange = [this] { owner.processor.getPreview().seek (seek.getValue()); };
        addChildComponent (button);
        addChildComponent (seek);
    }

    void update (int newRow)
    {
        row = newRow;
        const auto& t = owner.processor.getTracks()[(size_t) row];
        const auto& preview = owner.processor.getPreview();
        const bool ready = t.isReady();
        const bool loaded = ready && owner.isLoaded (t);
        button.setVisible (! t.isBusy());
        if (! ready)
            button.setIcon (theme::Icon::retry, "Reintentar");
        else if (loaded && preview.isPlaying())
            button.setIcon (theme::Icon::pause, "Pausar");
        else
            button.setIcon (theme::Icon::play, "Escuchar");

        seek.setVisible (loaded);
        if (loaded)
        {
            if (! juce::approximatelyEqual (seek.getMaximum(), preview.getLength()))
                seek.setRange (0.0, juce::jmax (0.1, preview.getLength()));
            timerCallback();
            startTimerHz (20);
        }
        else
        {
            stopTimer();
        }
        repaint();
    }

    void resized() override
    {
        button.setBounds (buttonArea (getWidth()));
        seek.setBounds (barArea (contentArea (getWidth(), true)).expanded (SeekBar::grip, 8));
    }

    void paint (juce::Graphics& g) override
    {
        if (! seek.isVisible())
            return;
        g.setFont (theme::font (16.0f));
        g.setColour (theme::dimText);
        g.drawText (timeText (seek.getValue(), seek.getMaximum()), firstLine (contentArea (getWidth(), true)),
                    juce::Justification::centredRight, false);
    }

private:
    void timerCallback() override
    {
        if (! seek.isMouseButtonDown())
            seek.setValue (owner.processor.getPreview().getPosition(), juce::dontSendNotification);
        repaint (firstLine (contentArea (getWidth(), true)));
    }

    TrackList& owner;
    int row = -1;
    RowButton button;
    SeekBar seek;
};

TrackList::TrackList (DownloaderProcessor& p) : processor (p)
{
    list.setRowHeight (cardHeight + 8);
    list.setMultipleSelectionEnabled (true);
    list.setColour (juce::ListBox::backgroundColourId, theme::background);
    list.getViewport()->setScrollBarsShown (false, false, true, false); // con la rueda
    addAndMakeVisible (list);
}

void TrackList::refresh()
{
    list.updateContent();
    list.repaint();
}

void TrackList::resized()
{
    list.setBounds (getLocalBounds());
}

void TrackList::paintOverChildren (juce::Graphics& g)
{
    // Desvanece el borde si hay más temas para ese lado.
    const auto* view = list.getViewport();
    const int top = view->getViewPositionY();
    const int hidden = getNumRows() * list.getRowHeight() - 8 - top - getHeight();
    constexpr int fade = 28;
    const auto clear = theme::background.withAlpha (0.0f);
    if (top > 0)
    {
        g.setGradientFill (juce::ColourGradient::vertical (theme::background, 0.0f, clear, (float) fade));
        g.fillRect (0, 0, getWidth(), fade);
    }
    if (hidden > 0)
    {
        const int y = getHeight() - fade;
        g.setGradientFill (juce::ColourGradient::vertical (clear, (float) y, theme::background, (float) getHeight()));
        g.fillRect (0, y, getWidth(), fade);
    }
}

bool TrackList::isLoaded (const TrackRow& t) const
{
    return t.path.isNotEmpty() && processor.getPreview().currentFile() == juce::File (t.path);
}

juce::Component* TrackList::refreshComponentForRow (int row, bool, juce::Component* existing)
{
    if (row < 0 || row >= getNumRows())
    {
        delete existing;
        return nullptr;
    }
    auto* controls = existing != nullptr ? static_cast<RowControls*> (existing) : new RowControls (*this);
    controls->update (row);
    return controls;
}

int TrackList::getNumRows()
{
    return (int) processor.getTracks().size();
}

void TrackList::paintListBoxItem (int row, juce::Graphics& g, int width, int, bool selected)
{
    auto& tracks = processor.getTracks();
    if (row < 0 || row >= (int) tracks.size())
        return;
    const auto& t = tracks[(size_t) row];
    using S = TrackRow::Status;
    const bool ready = t.isReady();
    auto area = juce::Rectangle<int> (0, 0, width, cardHeight);
    g.setColour (selected ? theme::rowSelected : theme::panel);
    g.fillRoundedRectangle (area.toFloat(), theme::corner);
    area.removeFromLeft (9);
    area.removeFromRight (margin);

    // Portada.
    const auto coverArea = area.removeFromLeft (coverSize).withSizeKeepingCentre (coverSize, coverSize);
    g.setOpacity (ready || t.isBusy() ? 1.0f : 0.35f);
    if (auto img = processor.getCovers().get (t.info.coverUrl); img.isValid())
    {
        const juce::Graphics::ScopedSaveState clip (g); // las miniaturas 16:9 se recortan
        juce::Path rounded;
        rounded.addRoundedRectangle (coverArea.toFloat(), 12.0f);
        g.reduceClipRegion (rounded);
        g.drawImage (img, coverArea.toFloat(), juce::RectanglePlacement::centred | juce::RectanglePlacement::fillDestination);
    }
    else
    {
        g.setColour (theme::background);
        g.fillRoundedRectangle (coverArea.toFloat(), 12.0f);
    }
    area.removeFromLeft (14);

    const auto titleFont = theme::font (17.0f, true);
    const auto smallFont = theme::font (16.0f);
    const bool loaded = ready && isLoaded (t);
    if (t.isBusy() || loaded)
    {
        // Título · artista y porcentaje (o tiempo); abajo, la barra.
        const auto content = contentArea (width, loaded);
        auto line = firstLine (content);
        g.setFont (smallFont);
        g.setColour (theme::text);
        if (loaded) // el tiempo y la barra los dibuja RowControls
        {
            const double total = processor.getPreview().getLength();
            line.removeFromRight (textWidth (smallFont, timeText (total, total)));
        }
        else
        {
            const auto text = progressText (t);
            g.drawText (text, line.removeFromRight (textWidth (smallFont, text)), juce::Justification::centredRight, false);
            const auto bar = barArea (content).toFloat();
            drawBar (g, bar, bar.getWidth() * progressAmount (t));
        }
        line.removeFromRight (12);

        g.setFont (titleFont);
        g.setColour (theme::text);
        g.drawText (t.info.title, line.removeFromLeft (juce::jmin (line.getWidth(), textWidth (titleFont, t.info.title))),
                    juce::Justification::centredLeft, true);
        if (line.getWidth() > 40)
        {
            g.setFont (smallFont);
            g.setColour (theme::dimText);
            g.drawText (juce::String::fromUTF8 (" ·  ") + t.info.artist(), line, juce::Justification::centredLeft, true);
        }
        return;
    }
    area.removeFromRight (buttonSize + margin);

    // Duración, o qué pasó.
    const auto state = t.status == S::failed      ? juce::String::fromUTF8 ("Falló")
                       : t.status == S::cancelled ? juce::String ("Cancelado")
                       : t.status == S::done && ! ready ? juce::String::fromUTF8 ("Se borró")
                                                        : formatDuration (t.info.durationS);
    g.setFont (smallFont);
    g.setColour (t.status == S::failed ? theme::error : theme::dimText);
    g.drawText (state, area.removeFromRight (textWidth (smallFont, state)), juce::Justification::centredRight, false);
    area.removeFromRight (12);

    // Título, y abajo artista · álbum con el punto del color del servicio.
    g.setColour (theme::text);
    g.setFont (titleFont);
    g.drawText (t.info.title, area.removeFromTop (cardHeight / 2).withTrimmedTop (12), juce::Justification::centredLeft, true);
    auto sub = area.removeFromTop (23);
    g.setColour (theme::forService (t.info.service));
    g.fillEllipse (sub.removeFromLeft (7).withSizeKeepingCentre (7, 7).toFloat());
    sub.removeFromLeft (6);
    auto text = t.info.artist();
    if (t.info.album.isNotEmpty() && t.info.album != t.info.title)
        text << juce::String::fromUTF8 ("  ·  ") << t.info.album;
    g.setColour (theme::dimText);
    g.setFont (smallFont);
    g.drawText (text, sub, juce::Justification::centredLeft, true);
}

void TrackList::buttonClicked (int row)
{
    if (row < 0 || row >= getNumRows())
        return;
    const auto& t = processor.getTracks()[(size_t) row];
    if (! t.isReady())
    {
        processor.retry (row);
        return;
    }
    auto& preview = processor.getPreview();
    if (isLoaded (t) && preview.isPlaying())
        preview.pause();
    else
        preview.play (juce::File (t.path));
}

juce::var TrackList::getDragSourceDescription (const juce::SparseSet<int>& rows)
{
    juce::Array<juce::var> paths;
    auto& tracks = processor.getTracks();
    for (int i = 0; i < rows.size(); ++i)
    {
        const int r = rows[i];
        if (r >= 0 && r < (int) tracks.size() && tracks[(size_t) r].isReady())
            paths.add (tracks[(size_t) r].path);
    }
    return paths.isEmpty() ? juce::var() : juce::var (paths);
}

void TrackList::deleteKeyPressed (int)
{
    // Supr quita de la lista (no borra el archivo).
    auto rows = list.getSelectedRows();
    list.deselectAllRows();
    processor.removeTracks (rows);
}
} // namespace dl
