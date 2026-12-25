package com.gmsmartbus.console

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme

class MainActivity:ComponentActivity(){
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  ReleaseUpdates.schedule(this)
  window.statusBarColor=android.graphics.Color.rgb(16,58,49)
  window.navigationBarColor=android.graphics.Color.rgb(243,247,245)
  setContent{MaterialTheme(colorScheme=lightColorScheme(primary=green,secondary=dark,background=pale)){
   NativeConsole()
  }}
 }
}
