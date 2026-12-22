#include "Camera.hpp"
#include <glm/gtc/matrix_transform.hpp>
#include <algorithm>
#include <cmath>
void Camera::rotate(glm::vec2 delta){
    yaw_=std::remainder(yaw_+delta.x*SENSITIVITY,360.0f);
    pitch_=std::clamp(pitch_-delta.y*SENSITIVITY,-89.0f,89.0f);
}
glm::vec3 Camera::forward()const{
    const float y=glm::radians(yaw_),p=glm::radians(pitch_);
    return {std::cos(y)*std::cos(p),std::sin(p),std::sin(y)*std::cos(p)};
}
glm::vec3 Camera::horizontalForward()const{
    const float y=glm::radians(yaw_);
    return {std::cos(y),0.0f,std::sin(y)};
}
glm::vec3 Camera::right()const{return glm::normalize(glm::cross(horizontalForward(),glm::vec3(0,1,0)));}
glm::mat4 Camera::view()const{return glm::lookAt(position_,position_+forward(),glm::vec3(0,1,0));}
glm::mat4 Camera::projection(float aspect)const{return glm::perspective(glm::radians(75.0f),aspect,0.05f,250.0f);}
