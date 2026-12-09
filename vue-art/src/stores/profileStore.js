import { defineStore } from "pinia"
import {ref, onBeforeMount} from 'vue'
import axios from 'axios'
import Cookies from 'js-cookie'
import { notify } from '@kyvg/vue3-notification'

function handleOTPError(error){
    const status = error.response?.status
    console.log(error)
    if (status===400){
        notify({
            type: 'error',
            title: 'Ошибка',
            text: 'TOTP-код неверный или устарел',
            })
    }
}

const useProfileStore = defineStore('profileStore',()=>{
    const is_authenticated = ref(false)
    const username = ref()
    const isSuperuser = ref(false)
    const otpRequired = ref(false)
    const otpFirstRequired = ref(false)
    const otpUri = ref(null)
    const userId = ref(null) 

    async function fetchMe() {
        axios.defaults.headers.common['X-CSRFToken'] = Cookies.get("csrftoken")
        const r = await axios.get("/api/profile/me/")
        is_authenticated.value = r.data.is_authenticated
        username.value = r.data.is_authenticated ? r.data.username : null
        isSuperuser.value = r.data.is_authenticated ? r.data.is_superuser : false
    }

    onBeforeMount(() => {
        fetchMe()
    })

    async function login(username, password) {
        console.log(username)
        console.log(password)
        const r = await axios.post('/api/profile/login/',{
            username: username,
            password: password,
        })
        
        otpRequired.value = r.data.otp_required || false
        otpFirstRequired.value = r.data.otp_setup_required || false
        otpUri.value = r.data.otp_uri || null
        userId.value = r.data.user_id || null

        return r.data
    }

    async function confirmOtp(key){
        const r = await axios.post('/api/profile/confirm-otp/', {
            key: key,
            user_id: userId.value
        })

        if (r.data.success) {
            otpRequired.value = false
            otpFirstRequired.value = false
            otpUri.value = null
            userId.value = null

            await fetchMe()
        }

        return r.data
    }

    async function otpLogin(key) {
        try{ 
            const r = await axios.post('/api/profile/otp-login/', {
                key: key,
                user_id: userId.value
            })

            if (r.data.success) {
                otpRequired.value = false
                userId.value = null

                await fetchMe()
            }

            return r.data
        }
        catch(error){
            handleOTPError(error)
        }
    }

    async function logout(params) {
        await axios.post("/api/profile/logout/")
        fetchMe()
    }

    return{
        is_authenticated,
        username,
        fetchMe, 
        login,
        logout,
        isSuperuser,

        otpRequired,
        otpFirstRequired,
        otpUri,
        userId,

        confirmOtp,
        otpLogin
    }
})

export default useProfileStore