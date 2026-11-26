plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}
val snapDragonApiBaseUrl = providers.gradleProperty("SNAPDRAGON_API_BASE_URL")
    .orElse("https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev")
    .get()
require(snapDragonApiBaseUrl.startsWith("https://")) {
    "SNAPDRAGON_API_BASE_URL must use HTTPS"
}
android {
    namespace = "com.snapdragon.client"
    compileSdk = 35
    defaultConfig {
        applicationId = "com.snapdragon.client"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0.0"
        buildConfigField("String", "SNAPDRAGON_API_BASE_URL", "\"$snapDragonApiBaseUrl\"")
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}
dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(composeBom)
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
