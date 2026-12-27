// Colores y LookAndFeel de Downloader (los de los servicios, iguales a la consola).
#pragma once

#include "Protocol.h"
#include <juce_gui_basics/juce_gui_basics.h>

namespace dl::theme
{
const juce::Colour spotify { 0xff1db954 };
const juce::Colour youtube { 0xffff0033 };
const juce::Colour soundcloud { 0xffff5500 };

const juce::Colour background { 0xff191919 };
const juce::Colour panel { 0xff242424 };
const juce::Colour rowSelected { 0xff303030 };
const juce::Colour pill { 0xff2a2a2a };        // cuadro del link
const juce::Colour button { 0xff333333 };
const juce::Colour buttonOver { 0xff444444 };
const juce::Colour text { 0xffffffff };
const juce::Colour dimText { 0xff8f8f8f };
const juce::Colour error { 0xffff7a7a };
constexpr float corner = 18.0f;

juce::Font font (float height, bool bold = false); // Arial

juce::Colour forService (Service s);

// Cuadrado de esquinas bien suaves (superelipse), para los botones chicos.
juce::Path squircle (juce::Rectangle<float> area, float radius);

// Íconos de Phosphor (licencia MIT, ver docs/LICENCIAS.md), centrados en `area`.
enum class Icon { folder, play, pause, retry, go };
void drawIcon (juce::Graphics&, Icon, juce::Rectangle<float> area, float size, juce::Colour);

class LookAndFeel : public juce::LookAndFeel_V4
{
public:
    LookAndFeel();
    juce::Font getTextButtonFont (juce::TextButton&, int) override { return font (17.0f, true); }
    void drawButtonBackground (juce::Graphics&, juce::Button&, const juce::Colour&, bool highlighted, bool down) override;
};
} // namespace dl::theme
