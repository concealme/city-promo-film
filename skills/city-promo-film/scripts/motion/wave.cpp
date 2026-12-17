// Optional fused evaluation of the damped radial wave slope.
#include <cmath>

extern "C" void slope(float *out, int w, int h, float cx, float cy, float aspect,
                      float radius, float spread, float wavelength) {
    constexpr float tau = 6.283185307179586f;
    for (int j = 0; j < h; ++j) {
        const float y = (j - cy) / aspect;
        for (int i = 0; i < w; ++i) {
            const float x = i - cx;
            const float r = std::sqrt(x*x + y*y);
            const float distance = r - radius;
            const float z = distance / spread;
            out[j*w + i] = std::abs(z) > 4 ? 0 :
                std::exp(-z*z) * std::sin(tau*distance / wavelength);
        }
    }
}
