#include "Renderer.hpp"
#include <glm/gtc/type_ptr.hpp>
#include <vector>
#include <iostream>
namespace{
struct Vertex{glm::vec3 position,color;};
constexpr const char* VS=R"(#version 330 core
layout(location=0)in vec3 position;
layout(location=1)in vec3 color;
uniform mat4 vp;
out vec3 vertexColor;
void main(){vertexColor=color;gl_Position=vp*vec4(position,1.0);}
)";
constexpr const char* FS=R"(#version 330 core
in vec3 vertexColor;
out vec4 fragment;
void main(){fragment=vec4(vertexColor,1.0);}
)";
GLuint compile(GLenum type,const char* source){
    GLuint shader=glCreateShader(type);
    glShaderSource(shader,1,&source,nullptr);
    glCompileShader(shader);
    GLint success=0;glGetShaderiv(shader,GL_COMPILE_STATUS,&success);
    if(!success){char log[2048]{};glGetShaderInfoLog(shader,2048,nullptr,log);std::cerr<<log<<'\n';glDeleteShader(shader);return 0;}
    return shader;
}
void quad(std::vector<Vertex>& v,glm::vec3 a,glm::vec3 b,glm::vec3 c,glm::vec3 d,glm::vec3 color){
    v.insert(v.end(),{{a,color},{b,color},{c,color},{a,color},{c,color},{d,color}});
}
void box(std::vector<Vertex>& v,glm::vec3 a,glm::vec3 b,glm::vec3 color){
    glm::vec3 p[8]={{a.x,a.y,a.z},{b.x,a.y,a.z},{b.x,b.y,a.z},{a.x,b.y,a.z},{a.x,a.y,b.z},{b.x,a.y,b.z},{b.x,b.y,b.z},{a.x,b.y,b.z}};
    quad(v,p[0],p[3],p[2],p[1],color*0.78f);
    quad(v,p[4],p[5],p[6],p[7],color*0.90f);
    quad(v,p[0],p[4],p[7],p[3],color*0.72f);
    quad(v,p[1],p[2],p[6],p[5],color*0.85f);
    quad(v,p[3],p[7],p[6],p[2],color);
    quad(v,p[0],p[1],p[5],p[4],color*0.55f);
}
}
Renderer::~Renderer(){
    if(vbo_)glDeleteBuffers(1,&vbo_);
    if(vao_)glDeleteVertexArrays(1,&vao_);
    if(program_)glDeleteProgram(program_);
}
bool Renderer::initialize(){
    GLuint vs=compile(GL_VERTEX_SHADER,VS),fs=compile(GL_FRAGMENT_SHADER,FS);
    if(!vs||!fs){if(vs)glDeleteShader(vs);if(fs)glDeleteShader(fs);return false;}
    program_=glCreateProgram();
    glAttachShader(program_,vs);glAttachShader(program_,fs);glLinkProgram(program_);
    glDeleteShader(vs);glDeleteShader(fs);
    GLint success=0;glGetProgramiv(program_,GL_LINK_STATUS,&success);
    if(!success){char log[2048]{};glGetProgramInfoLog(program_,2048,nullptr,log);std::cerr<<log<<'\n';return false;}
    vpLocation_=glGetUniformLocation(program_,"vp");
    std::vector<Vertex> vertices;
    vertices.reserve(4096);
    for(int x=-10;x<10;++x)for(int z=-10;z<10;++z){
        float a=x*4.0f,b=z*4.0f;
        glm::vec3 color=((x+z)%2==0)?glm::vec3(0.65f,0.67f,0.69f):glm::vec3(0.69f,0.71f,0.73f);
        quad(vertices,{a,0,b},{a,0,b+4},{a+4,0,b+4},{a+4,0,b},color);
    }
    const glm::vec3 concrete{0.88f,0.89f,0.90f},accent{0.85f,0.15f,0.07f};
    box(vertices,{-3,0,-6},{3,0.8f,-3},concrete);
    box(vertices,{-3,0,-6.15f},{3,0.8f,-6},accent);
    box(vertices,{-5,0,-14},{-1,2,-9},concrete);
    box(vertices,{2,0,-15},{6,3,-10},concrete);
    box(vertices,{-12,0,-20},{-8,7,4},concrete);
    box(vertices,{9,0,-20},{14,9,4},concrete);
    box(vertices,{-4,0,-26},{4,5,-22},concrete);
    vertexCount_=static_cast<GLsizei>(vertices.size());
    glGenVertexArrays(1,&vao_);glGenBuffers(1,&vbo_);
    glBindVertexArray(vao_);glBindBuffer(GL_ARRAY_BUFFER,vbo_);
    glBufferData(GL_ARRAY_BUFFER,vertices.size()*sizeof(Vertex),vertices.data(),GL_STATIC_DRAW);
    glVertexAttribPointer(0,3,GL_FLOAT,GL_FALSE,sizeof(Vertex),reinterpret_cast<void*>(offsetof(Vertex,position)));
    glEnableVertexAttribArray(0);
    glVertexAttribPointer(1,3,GL_FLOAT,GL_FALSE,sizeof(Vertex),reinterpret_cast<void*>(offsetof(Vertex,color)));
    glEnableVertexAttribArray(1);
    glBindVertexArray(0);
    glEnable(GL_DEPTH_TEST);glEnable(GL_CULL_FACE);
    glCullFace(GL_BACK);glFrontFace(GL_CCW);
    glClearColor(0.56f,0.73f,0.88f,1.0f);
    return true;
}
void Renderer::render(const glm::mat4& view,const glm::mat4& projection)const{
    glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
    glUseProgram(program_);
    const glm::mat4 vp=projection*view;
    glUniformMatrix4fv(vpLocation_,1,GL_FALSE,glm::value_ptr(vp));
    glBindVertexArray(vao_);
    glDrawArrays(GL_TRIANGLES,0,vertexCount_);
}
