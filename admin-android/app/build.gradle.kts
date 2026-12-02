plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "com.snapdragon.admin"
    compileSdk = 35

    defaultConfig {
        val configuredApiBaseUrl = providers.gradleProperty("SNAPDRAGON_API_BASE_URL").orElse("https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev").get()
        require(configuredApiBaseUrl.isEmpty() || configuredApiBaseUrl.startsWith("https://", ignoreCase = true)) {
            "SNAPDRAGON_API_BASE_URL must be an HTTPS origin"
        }
        val escapedApiBaseUrl = configuredApiBaseUrl
            .replace("\\", "\\\\")
            .replace("\"", "\\\"")
        buildConfigField("String", "API_BASE_URL", "\"$escapedApiBaseUrl\"")
        val dashboardOrigin = providers.gradleProperty("SNAPDRAGON_ADMIN_DASHBOARD_ORIGIN")
            .orElse("https://snapdragon.bbtt77290.workers.dev").get()
        require(dashboardOrigin.startsWith("https://", ignoreCase = true)) {
            "SNAPDRAGON_ADMIN_DASHBOARD_ORIGIN must be HTTPS"
        }
        val escapedDashboardOrigin = dashboardOrigin.replace("\\", "\\\\").replace("\"", "\\\"")
        buildConfigField("String", "ADMIN_DASHBOARD_ORIGIN", "\"$escapedDashboardOrigin\"")
        applicationId = "com.snapdragon.admin"
        minSdk = 26
        targetSdk = 35
        versionCode = providers.gradleProperty("ADMIN_VERSION_CODE").orElse("1").get().toInt()
        versionName = providers.gradleProperty("ADMIN_VERSION_NAME").orElse("0.1.0").get()
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    signingConfigs {
        create("adminRelease") {
            val keystorePath = System.getenv("ADMIN_KEYSTORE_PATH")
            storeFile = if (keystorePath.isNullOrBlank()) file("$buildDir/empty-admin-release.keystore") else file(keystorePath)
            storePassword = System.getenv("ADMIN_KEYSTORE_PASSWORD") ?: ""
            keyAlias = System.getenv("ADMIN_KEY_ALIAS") ?: ""
            keyPassword = System.getenv("ADMIN_KEY_PASSWORD") ?: ""
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
        }
        release {
            signingConfig = signingConfigs.getByName("adminRelease")
            isMinifyEnabled = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(composeBom)
    androidTestImplementation(composeBom)

    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    debugImplementation("androidx.compose.ui:ui-tooling")

    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test:runner:1.6.2")
}
