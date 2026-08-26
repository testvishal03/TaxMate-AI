import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { authApi } from '../api'; import { tokenStore } from '../api/client'; import type { User } from '../types'
interface AuthValue {user:User|null;loading:boolean;login:(email:string,password:string)=>Promise<void>;register:(full_name:string,email:string,password:string)=>Promise<void>;logout:()=>Promise<void>}
const AuthContext=createContext<AuthValue|null>(null)
export function AuthProvider({children}:{children:ReactNode}){
  const [user,setUser]=useState<User|null>(null),[loading,setLoading]=useState(true)
  useEffect(()=>{if(!tokenStore.access()){setLoading(false);return} authApi.me().then(setUser).catch(()=>tokenStore.clear()).finally(()=>setLoading(false))},[])
  const login=async(email:string,password:string)=>{const t=await authApi.login({email,password});tokenStore.save(t);setUser(t.user)}
  const register=async(full_name:string,email:string,password:string)=>{await authApi.register({full_name,email,password});await login(email,password)}
  const logout=async()=>{const token=tokenStore.refresh();try{if(token)await authApi.logout(token)}finally{tokenStore.clear();setUser(null)}}
  return <AuthContext.Provider value={{user,loading,login,register,logout}}>{children}</AuthContext.Provider>
}
export function useAuth(){const value=useContext(AuthContext);if(!value)throw new Error('AuthProvider missing');return value}

