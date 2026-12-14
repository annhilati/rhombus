---
title: Mod Development
icon: lucide/coffee
---

# Mod Development

While Rhombus is a Python-based tool and Minecraft mods are typically written in Java or Kotlin, you can seamlessly integrate Rhombus into your mod development workflow using the [Beet](https://mcbeet.dev/) toolchain. By hooking Beet into your build system, you can automatically generate your worldgen data (like density functions) alongside your regular mod compilation.

The most common approach is to add a custom execution task to your build process that triggers the Beet pipeline and outputs directly into your mod's resources directory.

## 1. Setting Up the Project

Suppose you have a standard Fabric, Forge, or NeoForge project structure, and you want to keep your Python-based worldgen scripts isolated in a `terrain/` folder while keeping `src/main/resources/` strictly for hand-written mod sources:

```tree
my-mod/
├─ build.gradle
├─ terrain/                  # holds your Rhombus definitions
│  ├─ .gitignore             # ignores out/
│  ├─ beet.yaml
│  ├─ build.py
│  └─ out/                   # contains the datapack built from terrain/ and src/main/resources/
│     └─ ...
└─ src/
   └─ main/
      ├─ java/
      │  └─ ...
      └─ resources/
         └─ data/            # holds your hand-written datapack data
            └─ mymod/
               ├─ recipes/
               ├─ tags/
               └─ ...
```


## 2. Configuring the Build System

=== ":simple-gradle: Gradle"

    Add a custom `Exec` task to your `build.gradle` (or `build.gradle.kts`) to run Beet. Hooking this task into `processResources` ensures that your Rhombus-generated JSON files are created before the mod jar is packaged or the game is launched in your development environment.

    ```groovy title="build.gradle"
    // Register a task to run Beet
    tasks.register("generateWorldgen", Exec) {
        group = "build"
        description = "Runs the Beet pipeline to generate worldgen data via Rhombus."
        
        // Define the working directory to keep paths relative to the beet configuration
        workingDir = file("terrain")
        
        // Basic cross-platform execution handling for Beet
        if (System.getProperty("os.name").toLowerCase().contains("windows")) {
            commandLine "cmd", "/c", "beet"
        } else {
            commandLine "beet"
        }
    }

    // Put Beet's merged output first so modified data/ files take precedence over raw src/main/resources
    sourceSets {
        main {
            resources {
                setSrcDirs([file("terrain/out/terrain_data_pack"), file("src/main/resources")])
            }
        }
    }

    // Ensure the data is generated before resources are processed into the build
    processResources {
        dependsOn(generateWorldgen)
        duplicatesStrategy = DuplicatesStrategy.EXCLUDE
    }
    ```

=== ":simple-apachemaven: Maven"

    If your project uses Maven, you can use the `exec-maven-plugin` to run Beet during the `generate-resources` phase and configure `<resources>` so that `data/` comes from Beet's merged output while non-datapack resources (`assets/`, mod metadata) come from `src/main/resources`:

    ```xml title="pom.xml"
    <build>
        <resources>
            <resource>
                <directory>src/main/resources</directory>
                <excludes>
                    <exclude>data/**</exclude>
                </excludes>
            </resource>
            <resource>
                <directory>terrain/out/terrain_data_pack</directory>
                <excludes>
                    <exclude>pack.mcmeta</exclude>
                </excludes>
            </resource>
        </resources>

        <plugins>
            <plugin>
                <groupId>org.codehaus.mojo</groupId>
                <artifactId>exec-maven-plugin</artifactId>
                <version>3.1.1</version>
                <executions>
                    <execution>
                        <id>generate-worldgen</id>
                        <phase>generate-resources</phase>
                        <goals>
                            <goal>exec</goal>
                        </goals>
                        <configuration>
                            <!-- Define the working directory to keep paths relative to the beet configuration -->
                            <workingDirectory>${project.basedir}/terrain</workingDirectory>
                            <executable>beet</executable>
                            <!-- Note: On Windows, if 'beet' is not recognized directly, you may need to use:
                                 <executable>cmd</executable>
                                 <arguments>
                                     <argument>/c</argument>
                                     <argument>beet</argument>
                                 </arguments>
                            -->
                        </configuration>
                    </execution>
                </executions>
            </plugin>
        </plugins>
    </build>
    ```

*Note: Ensure that Python and Beet are installed and available in your system's `PATH`.*

## 3. Configuring the Beet Project

Your `beet.yaml` configuration loads your mod's `src/main/resources` as the base datapack (read-only), runs your Rhombus script as a Beet plugin, and writes the merged datapack to `terrain/out/terrain_data_pack`:

```yaml title="terrain/beet.yaml"
data_pack:
  load:
    - ../src/main/resources

pipeline:
  - build # Refers to build.py in the same directory

output: out
```

Because Beet loads your existing `data/` files into `ctx.data`, your Rhombus script can freely add new files or modify existing ones (such as tags or noise settings) using Beet's built-in merging, without ever writing generated files back into `src/main/resources/`.

The further development of the density function follows the same principles as described in the rest of the documentation.

## 4. Running the Pipeline

In this setup, your Python script (`build.py`) acts as a standard Beet plugin. When evaluated by Beet, the script uses Rhombus to define your density functions and noises and implements them into `ctx.data`:

```python title="terrain/build.py"
from beet import Context
from rhombus import Density, Noise, noise

terrain_noise = Noise(-6, [1.0, 0.5])
main = noise(terrain_noise) * 0.5 + Density(0.25)


def beet_default(ctx: Context):
    main.implement(ctx.data, "mymod:main")
```

Whenever you build your mod (e.g., using `./gradlew build`) or run your client (`./gradlew runClient`), Gradle will automatically execute the `generateWorldgen` task. Beet will load your mod's `data/`, merge in everything generated by Rhombus into `terrain/out/terrain_data_pack/`, and `processResources` will package the merged result into your mod JAR without polluting `src/main/resources/`.