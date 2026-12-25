plugins { id("com.android.application"); id("org.jetbrains.kotlin.plugin.compose") }
android {
 namespace="com.gmsmartbus.console"
 compileSdk=36
 defaultConfig {
  minSdk=26
  targetSdk=36
  versionCode=12
  versionName="2.1.5"
  buildConfigField("String","DASHBOARD_URL","\"https://smartbus.example.com/\"")
  buildConfigField("String","SATELLITE_TILE_URL","\"${providers.gradleProperty("SATELLITE_TILE_URL").orNull ?: ""}\"")
  buildConfigField("String","SATELLITE_ATTRIBUTION","\"${providers.gradleProperty("SATELLITE_ATTRIBUTION").orNull ?: ""}\"")
 }
 buildFeatures { buildConfig=true; resValues=true; compose=true }
 flavorDimensions += "audience"
 productFlavors {
  create("platform") {
   dimension="audience"
   applicationId="com.gmsmartbus.superadmin"
   resValue("string","app_name","GM SmartBus Admin")
   buildConfigField("String","APP_MODE","\"platform\"")
   buildConfigField("String","APP_TITLE","\"Super Admin\"")
  }
  create("client") {
   dimension="audience"
   applicationId="com.gmsmartbus.clientadmin"
   resValue("string","app_name","GM SmartBus Client")
   buildConfigField("String","APP_MODE","\"client\"")
   buildConfigField("String","APP_TITLE","\"Client Admin\"")
  }
 }
 val releaseKeystore=providers.environmentVariable("SMARTBUS_KEYSTORE_PATH").orNull
 if(releaseKeystore!=null)signingConfigs { create("smartbusRelease") {
  storeFile=file(releaseKeystore)
  storePassword=providers.environmentVariable("SMARTBUS_KEYSTORE_PASSWORD").get()
  keyAlias="smartbus"
  keyPassword=providers.environmentVariable("SMARTBUS_KEY_PASSWORD").get()
 } }
 buildTypes {
  debug { applicationIdSuffix=".debug" }
  release {
   isMinifyEnabled=true
   proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"),"proguard-rules.pro")
   if(releaseKeystore!=null)signingConfig=signingConfigs.getByName("smartbusRelease")
  }
 }
}
dependencies {
 val bom=platform("androidx.compose:compose-bom:2026.04.01")
 implementation(bom)
 implementation("androidx.activity:activity-compose:1.12.4")
 implementation("androidx.compose.material3:material3")
 implementation("androidx.compose.ui:ui-tooling-preview")
 implementation("androidx.compose.material:material-icons-extended")
 implementation("org.maplibre.gl:android-sdk:11.11.0")
 implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
 debugImplementation("androidx.compose.ui:ui-tooling")
}
