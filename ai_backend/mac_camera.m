// macOS 13+. One explicitly selected internal video input. No audio or file output.
#import <AppKit/AppKit.h>
#import <AVFoundation/AVFoundation.h>
#import <CoreAudio/CoreAudio.h>
#include <math.h>

static AVCaptureDevice *internalCamera(void) {
    AVCaptureDeviceDiscoverySession *discovery =
        [AVCaptureDeviceDiscoverySession discoverySessionWithDeviceTypes:@[AVCaptureDeviceTypeBuiltInWideAngleCamera]
        mediaType:AVMediaTypeVideo position:AVCaptureDevicePositionUnspecified];
    for (AVCaptureDevice *device in discovery.devices) {
        if (device.connected && !device.isContinuityCamera &&
            device.transportType == kAudioDeviceTransportTypeBuiltIn &&
            [device.deviceType isEqual:AVCaptureDeviceTypeBuiltInWideAngleCamera]) return device;
    }
    return nil;  // Never use the default device or an index as a fallback.
}

int fp_device(char *name, int capacity) {
    @autoreleasepool {
        AVCaptureDevice *dev = internalCamera();
        if (!dev) return 0;
        snprintf(name, capacity, "%s", dev.localizedName.UTF8String);
        return 1;
    }
}

@interface FPFrames : NSObject <AVCaptureVideoDataOutputSampleBufferDelegate>
@property(nonatomic, strong) id latest;
@end
@implementation FPFrames
- (void)captureOutput:(AVCaptureOutput *)out didOutputSampleBuffer:(CMSampleBufferRef)buffer
       fromConnection:(AVCaptureConnection *)conn {
    @synchronized (self) { self.latest = (__bridge id)buffer; }
}
@end

static FPFrames *frames;
static AVCaptureSession *session;
static NSPanel *panel;
static NSImageView *picture;
static NSTextField *status;
static BOOL closed;

static void pump(void) {
    if (!NSApp) return;
    NSEvent *event;
    while ((event = [NSApp nextEventMatchingMask:NSEventMaskAny untilDate:[NSDate distantPast]
                           inMode:NSDefaultRunLoopMode dequeue:YES])) {
        if (event.type == NSEventTypeKeyDown && event.window == panel &&
            (event.keyCode == 53 || [event.charactersIgnoringModifiers.lowercaseString isEqual:@"q"])) {
            closed = YES;
        } else [NSApp sendEvent:event];
    }
    [NSApp updateWindows];
}

int fp_start(char *msg, int len) {
    @autoreleasepool {
        if (session) return -5;
        if ([AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo] == AVAuthorizationStatusNotDetermined) {
            [AVCaptureDevice requestAccessForMediaType:AVMediaTypeVideo completionHandler:^(BOOL allowed) {}];
            NSDate *until = [NSDate dateWithTimeIntervalSinceNow:45];
            while ([AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo] == AVAuthorizationStatusNotDetermined
                   && until.timeIntervalSinceNow > 0) {
                [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.05]];
            }
        }
        if ([AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo] != AVAuthorizationStatusAuthorized) return -1;
        AVCaptureDevice *dev = internalCamera();
        if (!dev) return -2;
        NSError *error = nil;
        AVCaptureDeviceInput *input = [AVCaptureDeviceInput deviceInputWithDevice:dev error:&error];
        if (!input) {
            snprintf(msg, len, "%s", error.localizedDescription.UTF8String ?: "");
            return -3;
        }
        AVCaptureSession *s = [AVCaptureSession new];
        [s beginConfiguration];
        if (![s canAddInput:input]) return -3;
        [s addInput:input];
        AVCaptureVideoDataOutput *out = [AVCaptureVideoDataOutput new];
        out.alwaysDiscardsLateVideoFrames = YES;
        if (![s canAddOutput:out]) return -4;
        frames = [FPFrames new];
        [out setSampleBufferDelegate:frames queue:dispatch_queue_create("focus.builtin", DISPATCH_QUEUE_SERIAL)];
        [s addOutput:out];
        if (![s canSetSessionPreset:AVCaptureSessionPreset640x480]) return -4;
        s.sessionPreset = AVCaptureSessionPreset640x480;
        out.videoSettings = @{(id)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_32BGRA)};
        [s commitConfiguration];
        closed = NO;
        session = s;
        [s startRunning];
        snprintf(msg, len, "%s", dev.localizedName.UTF8String);
        return 1;
    }
}

// Nonblocking. Transfer at most one fresh frame to the caller, never a queue.
int fp_read(uint8_t *dst, int capacity, int *width, int *height, double *age) {
    @autoreleasepool {
        if (panel) {
            pump();
            if (closed || !panel.visible) return -1;
        }
        __attribute__((objc_precise_lifetime)) id held;
        @synchronized (frames) { held = frames.latest; frames.latest = nil; }
        if (!held) return 0;
        CMSampleBufferRef sample = (__bridge CMSampleBufferRef)held;
        CVPixelBufferRef image = CMSampleBufferGetImageBuffer(sample);
        if (!image) return 0;
        size_t w = CVPixelBufferGetWidth(image), h = CVPixelBufferGetHeight(image);
        if (w*h*4 > (size_t)capacity || CVPixelBufferGetPixelFormatType(image) != kCVPixelFormatType_32BGRA) {
            fprintf(stderr, "Unexpected camera output: %zux%zu, type=0x%x\n", w,h,CVPixelBufferGetPixelFormatType(image));
            return -2;
        }
        if (CVPixelBufferLockBaseAddress(image,kCVPixelBufferLock_ReadOnly)) return 0;
        const uint8_t *src = CVPixelBufferGetBaseAddress(image);
        size_t stride = CVPixelBufferGetBytesPerRow(image);
        for (size_t row=0; row<h; ++row) memcpy(dst + row*w*4, src + row*stride, w*4);
        CVPixelBufferUnlockBaseAddress(image,kCVPixelBufferLock_ReadOnly);
        *width=(int)w; *height=(int)h;
        CMTime timestamp = CMSampleBufferGetPresentationTimeStamp(sample);
        CMTime now = CMClockGetTime(CMClockGetHostTimeClock());
        *age=CMTimeGetSeconds(CMTimeSubtract(now,timestamp));
        return 1;
    }
}

@interface FPPanel : NSPanel
@end
@implementation FPPanel
- (BOOL)canBecomeKeyWindow { return YES; }
@end

// A movable, non-activating native preview. Keyboard input stays in the game.
static void openPanel(int w, int h) {
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
    [NSApp finishLaunching];
    NSRect area = NSScreen.mainScreen.visibleFrame;
    CGFloat width = MIN(340.0,area.size.width * 0.29);
    CGFloat height = round(width * h/w);
    // Keep the top-right long-range target and the player's health readable.
    BOOL lower = [[[NSProcessInfo processInfo] environment][@"FOCUS_PREVIEW_ANCHOR"] isEqualToString:@"lower-left"];
    NSRect rect = lower ? NSMakeRect(NSMinX(area)+12,NSMinY(area)+12,width,height+32) :
        NSMakeRect(NSMaxX(area)-width-18,NSMaxY(area)-height-85,width,height+32);
    panel = [[FPPanel alloc] initWithContentRect:rect styleMask:NSWindowStyleMaskTitled |
            NSWindowStyleMaskClosable | NSWindowStyleMaskNonactivatingPanel
            backing:NSBackingStoreBuffered defer:NO];
    panel.title = @"Focus Probe  ·  Mac 内置相机";
    panel.releasedWhenClosed = NO;
    panel.hidesOnDeactivate = NO;
    panel.movableByWindowBackground = YES;
    panel.level = NSFloatingWindowLevel;
    panel.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary;
    panel.backgroundColor = [NSColor colorWithSRGBRed:0.07 green:0.10 blue:0.14 alpha:1];
    picture = [[NSImageView alloc] initWithFrame:NSMakeRect(0,32,width,height)];
    picture.imageScaling = NSImageScaleProportionallyUpOrDown;
    [panel.contentView addSubview:picture];
    status = [NSTextField labelWithString:@""];
    status.frame = NSMakeRect(10,6,width-20,20);
    status.font = [NSFont systemFontOfSize:13 weight:NSFontWeightMedium];
    status.alignment = NSTextAlignmentCenter;
    [panel.contentView addSubview:status];
    [panel orderFrontRegardless];
}

void fp_show(const uint8_t *rgb, int w, int h, const char *label, int active) {
    @autoreleasepool {
        if (!panel) openPanel(w,h);
        if (closed || !panel.visible) return;
        NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL
            pixelsWide:w pixelsHigh:h bitsPerSample:8 samplesPerPixel:3 hasAlpha:NO
            isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:3*w bitsPerPixel:24];
        memcpy(bitmap.bitmapData,rgb,(size_t)w*h*3);
        NSImage *image = [[NSImage alloc] initWithSize:NSMakeSize(w,h)];
        [image addRepresentation:bitmap];
        picture.image = image;
        status.stringValue = [NSString stringWithUTF8String:label];
        status.textColor = active ? [NSColor colorWithSRGBRed:0.37 green:0.96 blue:0.77 alpha:1] : NSColor.whiteColor;
        pump();
    }
}

int fp_visible(void) { return panel && panel.visible && !closed; }

void fp_stop(void) {
    @autoreleasepool {
        [session stopRunning];
        session = nil;
        frames = nil;
        [panel close];
        panel = nil; picture = nil; status = nil;
    }
}
