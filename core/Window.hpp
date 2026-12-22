#pragma once
#include <GLFW/glfw3.h>
class Window{
public:
    Window()=default;
    ~Window();
    Window(const Window&)=delete;
    Window& operator=(const Window&)=delete;
    bool initialize();
    bool shouldClose()const;
    void poll()const;
    void present()const;
    GLFWwindow* handle()const{return window_;}
    int width()const{return width_;}
    int height()const{return height_;}
private:
    GLFWwindow* window_=nullptr;
    int width_=1280,height_=720;
    bool initialized_=false;
    static void resize(GLFWwindow* window,int width,int height);
};
