#include "Application.hpp"
#include <algorithm>
#include <iostream>
bool Application::initialize(){
    if(!window_.initialize()){std::cerr<<"Window initialization failed\n";return false;}
    if(!renderer_.initialize()){std::cerr<<"Renderer initialization failed\n";return false;}
    input_.initialize(window_.handle());
    return true;
}
int Application::run(){
    if(!initialize())return 1;
    double previous=glfwGetTime(),accumulator=0.0;
    while(!window_.shouldClose()){
        const double start=glfwGetTime();
        accumulator+=std::min(start-previous,0.1);
        previous=start;
        window_.poll();
        input_.update();
        if(input_.down(GLFW_KEY_ESCAPE))break;
        camera_.rotate(input_.mouseDelta());
        while(accumulator>=FIXED_STEP){
            update(static_cast<float>(FIXED_STEP));
            accumulator-=FIXED_STEP;
        }
        const double updateEnd=glfwGetTime();
        if(window_.width()>0&&window_.height()>0){
            render();
            const double renderEnd=glfwGetTime();
            window_.present();
            const double end=glfwGetTime();
            profiler_.record(end-start,updateEnd-start,renderEnd-updateEnd,end-renderEnd);
        }else{
            accumulator=0.0;
            glfwWaitEventsTimeout(0.05);
        }
    }
    return 0;
}
void Application::update(float dt){
    glm::vec3 direction{0.0f};
    if(input_.down(GLFW_KEY_W))direction+=camera_.horizontalForward();
    if(input_.down(GLFW_KEY_S))direction-=camera_.horizontalForward();
    if(input_.down(GLFW_KEY_D))direction+=camera_.right();
    if(input_.down(GLFW_KEY_A))direction-=camera_.right();
    const float speed=input_.down(GLFW_KEY_LEFT_SHIFT)?7.0f:3.0f;
    if(glm::dot(direction,direction)>0.0f)camera_.move(glm::normalize(direction)*speed*dt);
}
void Application::render(){
    const float aspect=static_cast<float>(window_.width())/static_cast<float>(window_.height());
    renderer_.render(camera_.view(),camera_.projection(aspect));
}
