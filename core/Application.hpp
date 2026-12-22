#pragma once
#include "Window.hpp"
#include "graphics/Renderer.hpp"
#include "input/Input.hpp"
#include "camera/Camera.hpp"
#include "debug/Profiler.hpp"
class Application{
public:
    int run();
private:
    Window window_;
    Renderer renderer_;
    Input input_;
    Camera camera_;
    Profiler profiler_;
    bool initialize();
    void update(float dt);
    void render();
    static constexpr double FIXED_STEP=1.0/120.0;
};
