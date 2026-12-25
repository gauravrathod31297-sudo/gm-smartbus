package com.gmsmartbus.console

import org.json.JSONObject

private val stopCsvColumns=listOf("name","latitude","longitude","name_hi","name_mr","name_gu","address","landmark","active")

private fun csvCell(value:String,text:Boolean):String{
 val safe=if(text&&value.trimStart().firstOrNull() in listOf('=','+','-','@'))"'"+value else value
 return "\""+safe.replace("\"","\"\"")+"\""
}

internal fun stopsCsv(rows:List<JSONObject>):String=buildString{
 append(stopCsvColumns.joinToString(","));append("\r\n")
 rows.forEach{row->
  append(stopCsvColumns.map{column->csvCell(row.optString(column,""),column !in setOf("latitude","longitude","active"))}.joinToString(","))
  append("\r\n")
 }
}

internal fun stopSampleCsv():String=stopsCsv(listOf(JSONObject()
 .put("name","Factory Gate").put("latitude",23.02250000).put("longitude",72.57140000)
 .put("name_hi","फैक्ट्री गेट").put("name_mr","कारखाना गेट").put("name_gu","ફેક્ટરી ગેટ")
 .put("active",true)))
