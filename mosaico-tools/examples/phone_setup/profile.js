// SPDX-License-Identifier: Apache-2.0
mosaicoSetup({
  name: ['每日一句', 'Daily line'],
  privacy: ['仅在设备确认后保存到本应用。演练请只填 demo-1234。取消订阅或撤销授权需联系服务商。',
            'Saved privately after device confirmation. Use only demo-1234 for rehearsals. Revoke access with the provider.'],
  fields: [{id: 'service_key', label: ['服务密钥', 'Service key'], sensitive: true,
            replace: ['已设置，输入新值替换', 'Configured. Enter a replacement'],
            validate: value => /^[!-~]{1,256}$/.test(value),
            error: ['请输入 1–256 个非空白 ASCII 字符', 'Use 1–256 printable ASCII characters without spaces']}],
  encode: ({values}) => 'save\n' + values.service_key,
  remove: {prompt: ['移除本应用密钥？', 'Remove this app key?'],
           detail: ['不会清除系统网络。', 'Device Wi-Fi is unchanged.'], body: 'remove'}
});
