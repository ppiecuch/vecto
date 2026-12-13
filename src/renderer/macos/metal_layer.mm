#include "metal_layer.hpp"

#import <AppKit/AppKit.h>
#import <QuartzCore/CAMetalLayer.h>

namespace vecto::renderer::macos {
namespace {

// Qt's QNSView wraps the layer it is given in a QContainerLayer and keeps it as the
// content sublayer, so after -setLayer: the view's layer is no longer the Metal layer.
CAMetalLayer* existing_metal_layer(NSView* view) {
  CALayer* layer = view.layer;
  if ([layer isKindOfClass:[CAMetalLayer class]]) return (CAMetalLayer*)layer;
  for (CALayer* sublayer in layer.sublayers) {
    if ([sublayer isKindOfClass:[CAMetalLayer class]]) return (CAMetalLayer*)sublayer;
  }
  return nil;
}

}  // namespace

void* metal_layer_for_view(void* ns_view) {
  id object = (__bridge id)ns_view;
  if (![object isKindOfClass:[NSView class]]) return nullptr;
  NSView* view = (NSView*)object;
  CAMetalLayer* layer = existing_metal_layer(view);
  if (!layer) {
    layer = [CAMetalLayer layer];
    view.wantsLayer = YES;
    view.layer = layer;
  }
  const CGFloat scale = view.window ? view.window.backingScaleFactor : NSScreen.mainScreen.backingScaleFactor;
  layer.contentsScale = scale;
  layer.opaque = YES;
  // The view's layer tree retains the layer for as long as the canvas view lives.
  return (__bridge void*)layer;
}

}  // namespace vecto::renderer::macos
