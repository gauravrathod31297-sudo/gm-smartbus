package com.gmsmartbus.device

import org.junit.Assert.*
import org.junit.Test

class UpdatePolicyTest{
 @Test fun comparesPublishedPilotVersions(){
  assertTrue(isNewerRelease("0.7.8","0.7.9-pilot"))
  assertFalse(isNewerRelease("0.7.9","0.7.9-pilot"))
  assertFalse(isNewerRelease("0.7.10","0.7.9-pilot"))
  assertFalse(isNewerRelease("unknown","0.7.9-pilot"))
 }
}
