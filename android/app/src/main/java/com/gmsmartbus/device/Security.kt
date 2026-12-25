package com.gmsmartbus.device
import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.*
import javax.crypto.spec.GCMParameterSpec
class CredentialStore(private val c:Context){private val p=c.getSharedPreferences("device-auth",Context.MODE_PRIVATE);private val alias="gm-smartbus-token"
 private fun key()=KeyStore.getInstance("AndroidKeyStore").apply{load(null)}.let{ks->(ks.getKey(alias,null) as? javax.crypto.SecretKey)?:KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").apply{init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())}.generateKey()}
 fun save(token:String){val x=Cipher.getInstance("AES/GCM/NoPadding");x.init(Cipher.ENCRYPT_MODE,key());p.edit().putString("token",Base64.encodeToString(x.iv+x.doFinal(token.toByteArray()),Base64.NO_WRAP)).apply()}
 fun load():String?=p.getString("token",null)?.let{runCatching{val b=Base64.decode(it,Base64.NO_WRAP);val x=Cipher.getInstance("AES/GCM/NoPadding");x.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,b.copyOfRange(0,12)));String(x.doFinal(b.copyOfRange(12,b.size)))}.getOrNull()};fun clear(){p.edit().clear().apply()}}
