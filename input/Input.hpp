#pragma once
#include <GLFW/glfw3.h>
#include <glm/glm.hpp>
class Input{
public:
    void initialize(GLFWwindow* window);
    void update();
    bool down(int key)const;
    glm::vec2 mouseDelta()const{return delta_;}
private:
    GLFWwindow* window_=nullptr;
    double previousX_=0.0,previousY_=0.0;
    glm::vec2 delta_{0.0f};
};
