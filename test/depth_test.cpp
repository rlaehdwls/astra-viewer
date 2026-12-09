#include <OpenNI.h>
#include <cstdio>
using namespace openni;
int main() {
    if (OpenNI::initialize() != STATUS_OK) { printf("init: %s\n", OpenNI::getExtendedError()); return 1; }
    Device dev;
    if (dev.open(ANY_DEVICE) != STATUS_OK) { printf("open: %s\n", OpenNI::getExtendedError()); return 1; }
    printf("Device: %s %s\n", dev.getDeviceInfo().getVendor(), dev.getDeviceInfo().getName());
    VideoStream depth;
    if (depth.create(dev, SENSOR_DEPTH) != STATUS_OK || depth.start() != STATUS_OK) { printf("depth: %s\n", OpenNI::getExtendedError()); return 1; }
    VideoFrameRef f;
    for (int i = 0; i < 30; i++) {
        if (depth.readFrame(&f) != STATUS_OK) { printf("read failed\n"); break; }
        const DepthPixel* p = (const DepthPixel*)f.getData();
        int mid = (f.getHeight()/2) * f.getWidth() + f.getWidth()/2;
        if (i % 5 == 0) printf("frame %d  %dx%d  center depth = %u mm\n", f.getFrameIndex(), f.getWidth(), f.getHeight(), p[mid]);
    }
    depth.stop(); depth.destroy(); dev.close(); OpenNI::shutdown();
    return 0;
}
