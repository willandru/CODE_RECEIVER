#include "Window.hpp"
#include <glad/glad.h>
#include <iostream>
Window::~Window(){
    if(window_)glfwDestroyWindow(window_);
    if(initialized_)glfwTerminate();
}
bool Window::initialize(){
    if(!glfwInit())return false;
    initialized_=true;
    glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR,3);
    glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR,3);
    glfwWindowHint(GLFW_OPENGL_PROFILE,GLFW_OPENGL_CORE_PROFILE);
    glfwWindowHint(GLFW_DEPTH_BITS,24);
    glfwWindowHint(GLFW_STENCIL_BITS,0);
    glfwWindowHint(GLFW_SAMPLES,0);
    GLFWmonitor* monitor=glfwGetPrimaryMonitor();
    const GLFWvidmode* mode=monitor?glfwGetVideoMode(monitor):nullptr;
    if(mode){width_=mode->width;height_=mode->height;}
    window_=glfwCreateWindow(width_,height_,"PARKOUR",mode?monitor:nullptr,nullptr);
    if(!window_)return false;
    glfwMakeContextCurrent(window_);
    if(!gladLoadGLLoader(reinterpret_cast<GLADloadproc>(glfwGetProcAddress)))return false;
    glfwSwapInterval(0);
    glfwSetWindowUserPointer(window_,this);
    glfwSetFramebufferSizeCallback(window_,resize);
    glfwGetFramebufferSize(window_,&width_,&height_);
    glViewport(0,0,width_,height_);
    std::cout<<"OpenGL: "<<glGetString(GL_VERSION)<<"\nGPU: "<<glGetString(GL_RENDERER)<<'\n';
    return true;
}
void Window::resize(GLFWwindow* window,int width,int height){
    auto* self=static_cast<Window*>(glfwGetWindowUserPointer(window));
    if(self){self->width_=width;self->height_=height;}
    glViewport(0,0,width,height);
}
bool Window::shouldClose()const{return glfwWindowShouldClose(window_)!=0;}
void Window::poll()const{glfwPollEvents();}
void Window::present()const{glfwSwapBuffers(window_);}
