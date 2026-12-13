// macOS build of the canvas color surface: SDR only for now. The swapchain presents
// untagged sRGB through the CAMetalLayer; extended dynamic range (EDR) output would
// tag the layer here, mirroring win32_color_surface.cpp.
#include "../linux/wayland_color_surface.hpp"

namespace vecto::renderer::linux_platform {

struct WaylandColorSurface::State {
  WaylandPreferredDescription preferred;
};

std::unique_ptr<WaylandColorSurface> WaylandColorSurface::create(const LinuxNativeCanvas&, std::string& reason) {
  reason = "HDR canvas output is not available on macOS yet";
  return {};
}

WaylandColorSurface::WaylandColorSurface(std::unique_ptr<State> state) : state_(std::move(state)) {}
WaylandColorSurface::~WaylandColorSurface() = default;
bool WaylandColorSurface::poll() { return false; }
const WaylandPreferredDescription& WaylandColorSurface::preferred() const noexcept { return state_->preferred; }
bool WaylandColorSurface::set_scrgb(bool scrgb) { return !scrgb; }
bool WaylandColorSurface::scrgb() const noexcept { return false; }

bool hdr_transfer(std::uint32_t) noexcept { return false; }

}  // namespace vecto::renderer::linux_platform
