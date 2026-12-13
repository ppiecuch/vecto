#pragma once

namespace vecto::renderer::macos {

// Makes a native canvas NSView layer-backed by a CAMetalLayer (VK_EXT_metal_surface
// presents into it) and returns that layer; null when the view is not an NSView.
// The layer's contentsScale follows the view's backing scale, so Retina canvases
// present at physical resolution. Main thread only.
[[nodiscard]] void* metal_layer_for_view(void* ns_view);

}  // namespace vecto::renderer::macos
