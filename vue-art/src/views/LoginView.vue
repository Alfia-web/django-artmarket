<script setup>
import {ref, watch} from 'vue'
import useProfileStore from '@/stores/profileStore';
import QRCode from 'qrcode'

const profileStore = useProfileStore()
const username = ref("")
const password=ref("")
const otpCode = ref("")
const qrCodeImage = ref(null)

async function onLoginClick() {
    await profileStore.login(username.value, password.value)
}

async function onOtpClick() {
    if(profileStore.otpFirstRequired){
        await profileStore.confirmOtp(otpCode.value)
    }
    else if(profileStore.otpRequired){
        await profileStore.otpLogin(otpCode.value)
    }
    otpCode.value = ''
}

watch(() => profileStore.otpUri, async (uri) => {
    if(!uri){
        qrCodeImage.value = null
        return
    }

    qrCodeImage.value = await QRCode.toDataURL(uri)
})
</script>
<template>
    <notifications position="top right"/>
    <div class="d-flex justify-content-center p-4">
        <div v-if="profileStore.is_authenticated">
            <h4>Вход выполнен</h4>
        </div>
        <form
            v-else-if="!profileStore.otpRequired && !profileStore.otpFirstRequired"
            style="width: 350px"
            @submit.prevent.stop="onLoginClick">
            <div class="mb-3">
                <label class="form-label">Логин</label>
                <input
                    required
                    class="form-control"
                    v-model="username">
            </div>

            <div class="mb-3">
                <label class="form-label">Пароль</label>
                <input
                    required
                    type="password"
                    class="form-control"
                    v-model="password">
            </div>

            <button type="submit" class="btn btn-primary">
                Войти
            </button>
        </form>
        <form
            v-else
            style="width: 350px"
            @submit.prevent.stop="onOtpClick">
            <div class="mb-3">

                <h4 v-if="profileStore.otpSetupRequired">
                    Подключение аутентификатора
                </h4>

                <h4 v-else>
                    Подтверждение входа
                </h4>

                <div v-if="profileStore.otpFirstRequired">
                    <p>Отсканируйте QR-код приложением-аутентификатором:</p>

                    <img
                        v-if="qrCodeImage"
                        :src="qrCodeImage"
                        alt="QR-код для подключения аутентификатора"
                        width="220"
                    />

                    <p class="mt-3">
                        После сканирования введите код из приложения
                    </p>
                </div>

                <label class="form-label mt-3">
                    Введите одноразовый код
                </label>

                <input
                    required
                    class="form-control"
                    v-model="otpCode"
                    inputmode="numeric"
                    maxlength="6"
                    autocomplete="one-time-code"
                    placeholder="123456"
                >
            </div>

            <button type="submit" class="btn btn-primary">
                Подтвердить
            </button>
        </form>
    </div>
</template>
<style scoped></style>
