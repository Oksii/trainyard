/* Counts painted pixels and keeps the nearest surface per pixel: see overdraw.py. */
#include <math.h>
long raster(const double *p, const int *ids, long n, int W, int H, double *z, int *owner)
{
    long painted = 0;
    for (long t = 0; t < n; t++, p += 9) {
        double x[3], y[3], d[3];
        for (int k = 0; k < 3; k++) {
            d[k] = p[k*3+2];
            x[k] = (p[k*3]/d[k]+1)*W/2;
            y[k] = H/2.0-p[k*3+1]/d[k]*W/2;
        }
        double area = (x[1]-x[0])*(y[2]-y[0])-(x[2]-x[0])*(y[1]-y[0]);
        if (fabs(area) < 1e-9) continue;
        int x0 = fmax(0, floor(fmin(x[0], fmin(x[1], x[2])))), x1 = fmin(W-1, ceil(fmax(x[0], fmax(x[1], x[2]))));
        int y0 = fmax(0, floor(fmin(y[0], fmin(y[1], y[2])))), y1 = fmin(H-1, ceil(fmax(y[0], fmax(y[1], y[2]))));
        for (int j = y0; j <= y1; j++)
            for (int i = x0; i <= x1; i++) {
                double a = i+.5, b = j+.5;
                double u = ((x[1]-a)*(y[2]-b)-(x[2]-a)*(y[1]-b))/area, v = ((x[2]-a)*(y[0]-b)-(x[0]-a)*(y[2]-b))/area, w = 1-u-v;
                if (u < 0 || v < 0 || w < 0) continue;
                painted++;
                double near = u/d[0]+v/d[1]+w/d[2];
                if (near > z[j*W+i]) { z[j*W+i] = near; owner[j*W+i] = ids[t]; }
            }
    }
    return painted;
}
