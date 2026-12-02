#import <AppKit/AppKit.h>
#import <OpenGL/CGLRenderers.h>
#import <objc/runtime.h>
#include <stdlib.h>
#include <string.h>

typedef NSOpenGLPixelFormat *(*PixelFormatInit)(
    NSOpenGLPixelFormat *, SEL, const NSOpenGLPixelFormatAttribute *);
static PixelFormatInit systemPixelFormat;

static NSOpenGLPixelFormat *softwarePixelFormat(
    NSOpenGLPixelFormat *format, SEL selector, const NSOpenGLPixelFormatAttribute *attributes)
{
    // GLFW's Cocoa backend starts its pixel format request with this flag.
    if (!attributes || attributes[0] != NSOpenGLPFAAccelerated)
        return systemPixelFormat(format, selector, attributes);

    const NSOpenGLPixelFormatAttribute software[] = {
        NSOpenGLPFARendererID, kCGLRendererGenericFloatID,
        NSOpenGLPFAOpenGLProfile, NSOpenGLProfileVersionLegacy,
        NSOpenGLPFAClosestPolicy,
        NSOpenGLPFAColorSize, 24,
        NSOpenGLPFAAlphaSize, 8,
        NSOpenGLPFADepthSize, 24,
        NSOpenGLPFAStencilSize, 8,
        NSOpenGLPFADoubleBuffer,
        0,
    };
    return systemPixelFormat(format, selector, software);
}

__attribute__((constructor)) static void selectSoftwareRenderer(void)
{
    if (strcmp(getprogname(), "wypas-client") != 0)
        return;

    unsetenv("DYLD_INSERT_LIBRARIES");
    Method method = class_getInstanceMethod(NSOpenGLPixelFormat.class, @selector(initWithAttributes:));
    systemPixelFormat = (PixelFormatInit)method_setImplementation(method, (IMP)softwarePixelFormat);
}
