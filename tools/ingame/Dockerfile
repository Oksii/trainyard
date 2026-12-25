# The ET: Legacy client headless, under Xvfb with Mesa's software OpenGL
# (llvmpipe), for tools/ingame.py. The client itself is not in the image: the
# tool mounts an install read-only at /game and the map's pk3 at /map.
FROM debian:stable-slim

# SDL is linked into the client statically and loads X11 and GL at runtime.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        xvfb xauth libgl1 libgl1-mesa-dri libglx-mesa0 \
        libx11-6 libxext6 libxrandr2 libxcursor1 libxi6 libxfixes3 libxss1 libxinerama1 libxxf86vm1 && \
    rm -rf /var/lib/apt/lists/*

COPY --chmod=755 shoot.sh /usr/local/bin/shoot

# The tool runs the image as the caller's uid, which has no home here.
ENV LIBGL_ALWAYS_SOFTWARE=1 \
    GALLIUM_DRIVER=llvmpipe \
    SDL_AUDIODRIVER=dummy \
    HOME=/tmp

ENTRYPOINT ["shoot"]
