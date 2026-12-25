package com.gmsmartbus.device

internal fun isNewerRelease(installed:String,published:String):Boolean{
 val pattern=Regex("^(\\d+)\\.(\\d+)\\.(\\d+)")
 val current=pattern.find(installed)?.groupValues?.drop(1)?.map(String::toInt)?:return false
 val offered=pattern.find(published)?.groupValues?.drop(1)?.map(String::toInt)?:return false
 return (0..2).firstOrNull{offered[it]!=current[it]}?.let{offered[it]>current[it]}?:false
}
