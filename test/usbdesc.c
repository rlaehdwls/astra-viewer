#include <libusb.h>
#include <stdio.h>
int main(void) {
    libusb_context *ctx; libusb_device **list;
    libusb_init(&ctx);
    ssize_t n = libusb_get_device_list(ctx, &list);
    for (ssize_t i = 0; i < n; i++) {
        struct libusb_device_descriptor dd; libusb_get_device_descriptor(list[i], &dd);
        if (dd.idVendor != 0x2bc5) continue;
        printf("%04x:%04x\n", dd.idVendor, dd.idProduct);
        struct libusb_config_descriptor *cfg; libusb_get_config_descriptor(list[i], 0, &cfg);
        for (int k = 0; k < cfg->bNumInterfaces; k++)
            for (int a = 0; a < cfg->interface[k].num_altsetting; a++) {
                const struct libusb_interface_descriptor *d = &cfg->interface[k].altsetting[a];
                printf(" if %d alt %d class %d eps %d\n", d->bInterfaceNumber, d->bAlternateSetting, d->bInterfaceClass, d->bNumEndpoints);
                for (int e = 0; e < d->bNumEndpoints; e++) {
                    const struct libusb_endpoint_descriptor *ep = &d->endpoint[e];
                    const char *t[] = {"ctrl","iso","bulk","intr"};
                    printf("   ep 0x%02x %s maxpkt %d\n", ep->bEndpointAddress, t[ep->bmAttributes & 3], ep->wMaxPacketSize);
                }
            }
        libusb_free_config_descriptor(cfg);
    }
    libusb_free_device_list(list, 1); libusb_exit(ctx);
}
