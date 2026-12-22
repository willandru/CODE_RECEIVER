#pragma once
#include <glad/glad.h>
#include <glm/glm.hpp>
class Renderer{
public:
    Renderer()=default;
    ~Renderer();
    Renderer(const Renderer&)=delete;
    Renderer& operator=(const Renderer&)=delete;
    bool initialize();
    void render(const glm::mat4& view,const glm::mat4& projection)const;
private:
    GLuint vao_=0,vbo_=0,program_=0;
    GLint vpLocation_=-1;
    GLsizei vertexCount_=0;
};
