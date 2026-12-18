---
icon: lucide/lightbulb
title: Introduction
---

![](https://raw.githubusercontent.com/annhilati/rhombus/main/docs/images/header.svg)

# Introduction

Density functions are Minecraft's way to describe, how terrain should look at a certain point.
Starting with 1.18.2, they are data driven, which means that terrain can be modified through a [datapack](https://minecraft.wiki/w/Data_pack), without the need to know how to program in Java. 

However, like many other things in datapacks, writing these is difficult due to the incomprehensible source format and the lack of good development environments.
In addition, the difficulty of density functions goes beyond mere development know-how and also requires a high degree of mathematical background knowledge and creativity — similar to the development of shaders.

*Rhombus* [ˈʁɔmbʊs] is an SDK that facilitates some of these aspects, primarily designed to speed up the work process when you already know what you are doing.

!!! info "Beet Interoperability"
    Rhombus is built on the datapack and resourcepack framework [Beet](https://github.com/mcbeet/beet) where it facilitates a lot of file handling. While absolutely not needed, it is recommended to use it with Rhombus.

