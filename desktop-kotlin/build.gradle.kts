plugins {
    kotlin("jvm") version "2.0.21"
    application
}

group = "com.zod.zdm"
version = "1.0.0"

repositories {
    mavenCentral()
}

kotlin {
    jvmToolchain(21)
}

application {
    mainClass.set("com.zod.zdm.TrayAppKt")
}

tasks.jar {
    manifest {
        attributes["Main-Class"] = "com.zod.zdm.TrayAppKt"
    }
    duplicatesStrategy = DuplicatesStrategy.EXCLUDE
    from(configurations.runtimeClasspath.get().map { if (it.isDirectory) it else zipTree(it) })
}
