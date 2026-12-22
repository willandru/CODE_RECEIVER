#pragma once
#include <glm/glm.hpp>
class Camera{
public:
    void rotate(glm::vec2 delta);
    void move(glm::vec3 displacement){position_+=displacement;}
    glm::mat4 view()const;
    glm::mat4 projection(float aspect)const;
    glm::vec3 forward()const;
    glm::vec3 horizontalForward()const;
    glm::vec3 right()const;
    glm::vec3 position()const{return position_;}
private:
    glm::vec3 position_{0.0f,1.72f,6.0f};
    float yaw_=-90.0f,pitch_=0.0f;
    static constexpr float SENSITIVITY=0.08f;
};
