#pragma once
#include <iostream>
#include <iomanip>
#include <cstdint>
class Profiler{
public:
    void record(double frame,double update,double render,double present){
        elapsed_+=frame;totalTime_+=frame;
        updateTime_+=update;renderTime_+=render;presentTime_+=present;
        ++frames_;++totalFrames_;
        if(elapsed_>=2.0&&frames_){
            const double scale=1000.0/static_cast<double>(frames_);
            std::cout<<std::fixed<<std::setprecision(2)
                <<"FPS Average: "<<static_cast<double>(totalFrames_)/totalTime_
                <<" | Frame: "<<elapsed_*scale<<" ms"
                <<" | Update: "<<updateTime_*scale<<" ms"
                <<" | Render CPU: "<<renderTime_*scale<<" ms"
                <<" | Present: "<<presentTime_*scale<<" ms\n";
            elapsed_=updateTime_=renderTime_=presentTime_=0.0;frames_=0;
        }
    }
private:
    double elapsed_=0.0,totalTime_=0.0,updateTime_=0.0,renderTime_=0.0,presentTime_=0.0;
    std::uint64_t frames_=0,totalFrames_=0;
};
