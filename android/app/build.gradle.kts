plugins {
    id("com.android.application") version "8.7.2"
}

android {
    namespace = "com.zod.zdm"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.zod.zdm"
        minSdk = 24
        targetSdk = 35
        versionCode = 300
        versionName = "3.0.0"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
}
