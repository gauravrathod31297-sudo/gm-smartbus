plugins { id("com.android.application"); id("org.jetbrains.kotlin.plugin.compose"); id("com.android.legacy-kapt") }
kapt { arguments { arg("room.schemaLocation", "$projectDir/schemas") } }
android { namespace="com.gmsmartbus.device"; compileSdk=36
 defaultConfig { applicationId="com.gmsmartbus.device"; minSdk=26; targetSdk=36; versionCode=36; versionName="0.7.24"; buildConfigField("String","API_BASE_URL","\"${providers.gradleProperty("API_BASE_URL").orNull ?: "https://example.invalid/api/"}\"")
  buildConfigField("String","SATELLITE_TILE_URL","\"${providers.gradleProperty("SATELLITE_TILE_URL").orNull ?: ""}\"")
  buildConfigField("String","SATELLITE_ATTRIBUTION","\"${providers.gradleProperty("SATELLITE_ATTRIBUTION").orNull ?: ""}\"")
  }
 buildFeatures { compose=true; buildConfig=true }
 val releaseKeystore = providers.environmentVariable("SMARTBUS_KEYSTORE_PATH").orNull
 if (releaseKeystore != null) {
  signingConfigs { create("smartbusRelease") {
   storeFile = file(releaseKeystore)
   storePassword = providers.environmentVariable("SMARTBUS_KEYSTORE_PASSWORD").get()
   keyAlias = "smartbus"
   keyPassword = providers.environmentVariable("SMARTBUS_KEY_PASSWORD").get()
  } }
 }
 buildTypes {
  debug { applicationIdSuffix=".debug" }
  release {
   isMinifyEnabled=true
   proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"),"proguard-rules.pro")
   if (releaseKeystore != null) signingConfig = signingConfigs.getByName("smartbusRelease")
  }
 }
}
dependencies { val bom=platform("androidx.compose:compose-bom:2026.04.01"); implementation(bom); androidTestImplementation(bom); implementation("androidx.activity:activity-compose:1.12.4"); implementation("androidx.compose.material3:material3"); implementation("androidx.compose.ui:ui-tooling-preview"); debugImplementation("androidx.compose.ui:ui-tooling"); implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.10.0"); implementation("androidx.lifecycle:lifecycle-runtime-compose:2.10.0"); implementation("androidx.room:room-runtime:2.8.4"); implementation("androidx.room:room-ktx:2.8.4"); kapt("androidx.room:room-compiler:2.8.4"); implementation("androidx.work:work-runtime-ktx:2.12.0"); implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2"); implementation("org.maplibre.gl:android-sdk:11.11.0"); testImplementation("junit:junit:4.13.2") }
