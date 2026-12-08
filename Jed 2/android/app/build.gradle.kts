plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.kapt")
}

android {
    namespace = "com.heimdall.sensor"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.heimdall.sensor.jed2"
        minSdk = 31          // Android 12 — required for the new Bluetooth runtime permissions
        targetSdk = 34       // Android 14 — foreground-service-type enforcement
        versionCode = 1
        versionName = "2.0.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        vectorDrawables { useSupportLibrary = true }

        // Compile-time defaults; overridable at runtime via the Settings screen (DataStore).
        // Base URL targets the home backend so a phone on that Wi-Fi works out of the box.
        // Credentials are NOT baked in — each user signs in with their own Jed account.
        buildConfigField("String", "DEFAULT_BACKEND_BASE_URL", "\"http://10.0.2.2:8000/\"")
        // Placeholder only: SettingsStore.ensureIdentity() mints a unique "jed-xxxxxx" id per
        // install at first launch, so fleet phones never collide on one sensor id.
        buildConfigField("String", "DEFAULT_SENSOR_ID", "\"jed-unset\"")
        buildConfigField("String", "DEFAULT_SENSOR_LABEL", "\"Jed_Unset\"")
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
        debug {
            isMinifyEnabled = false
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
    composeOptions {
        // Must match the Kotlin version above (1.9.24 -> 1.5.14).
        kotlinCompilerExtensionVersion = "1.5.14"
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

kapt {
    correctErrorTypes = true
    arguments {
        arg("room.schemaLocation", "$projectDir/schemas")
        arg("room.incremental", "true")
    }
}

dependencies {
    // --- Kotlin / coroutines ---
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.8.1")

    // --- Core / lifecycle ---
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.3")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.3")
    implementation("androidx.lifecycle:lifecycle-service:2.8.3")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.3")

    // --- Compose (BOM keeps all artifacts version-aligned) ---
    val composeBom = platform("androidx.compose:compose-bom:2024.06.00")
    implementation(composeBom)
    androidTestImplementation(composeBom)
    implementation("androidx.activity:activity-compose:1.9.0")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.navigation:navigation-compose:2.7.7")
    debugImplementation("androidx.compose.ui:ui-tooling")

    // --- Room (local buffer) ---
    implementation("androidx.room:room-runtime:2.6.1")
    implementation("androidx.room:room-ktx:2.6.1")
    kapt("androidx.room:room-compiler:2.6.1")

    // --- WorkManager (Wi-Fi-gated sync) ---
    implementation("androidx.work:work-runtime-ktx:2.9.0")

    // --- Location ---
    implementation("com.google.android.gms:play-services-location:21.3.0")

    // --- Networking: Retrofit + Moshi ---
    implementation("com.squareup.retrofit2:retrofit:2.11.0")
    implementation("com.squareup.retrofit2:converter-moshi:2.11.0")
    implementation("com.squareup.moshi:moshi:1.15.1")
    implementation("com.squareup.moshi:moshi-kotlin:1.15.1")
    kapt("com.squareup.moshi:moshi-kotlin-codegen:1.15.1")
    implementation("com.squareup.okhttp3:logging-interceptor:4.12.0")

    // --- Settings persistence ---
    implementation("androidx.datastore:datastore-preferences:1.1.1")

    // --- Map (offline-capable OSM tiles) ---
    implementation("org.osmdroid:osmdroid-android:6.1.18")

    // --- Test ---
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test.espresso:espresso-core:3.6.1")
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
}
