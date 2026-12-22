#include "Input.hpp"
void Input::initialize(GLFWwindow* window){
    window_=window;
    glfwSetInputMode(window_,GLFW_CURSOR,GLFW_CURSOR_DISABLED);
    if(glfwRawMouseMotionSupported())glfwSetInputMode(window_,GLFW_RAW_MOUSE_MOTION,GLFW_TRUE);
    glfwGetCursorPos(window_,&previousX_,&previousY_);
}
void Input::update(){
    double x=0.0,y=0.0;
    glfwGetCursorPos(window_,&x,&y);
    delta_={static_cast<float>(x-previousX_),static_cast<float>(y-previousY_)};
    previousX_=x;
    previousY_=y;
}
bool Input::down(int key)const{return glfwGetKey(window_,key)==GLFW_PRESS;}
