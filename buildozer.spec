# skipping update to build tools 33.0.0rc1 due to spec setting
# Check that aidl can be executed
# build-tools folder not found /home/runner/.buildozer/android/platform/android-sdk/build-tools
# Search for aidl
# aidl not found, please install it.
yes: standard output: broken pipe
Error: Process completed with exit code 1.
```

এর মূল কারণ হলো: Buildozer-এর `buildozer.spec` ফাইলে `android.skip_update = 1` (বা `android.accept_sdk_license` / `build-tools` আপডেট স্কিপ করার কোনো সেটিং) দেওয়া থাকায় Buildozer প্রয়োজনীয় `android-sdk/build-tools` ডাউনলোড বা আপডেট করেনি—ফলে `aidl` টুলটি পাওয়া যায়নি[cite: 26]।

---

### ১. কীভাবে সমস্যার সমাধান করবেন?

আপনার প্রজেক্টের `android_app/buildozer.spec` ফাইলটি খুলে নিচের সেটিংগুলো চেক ও ঠিক করুন:

1. **`android.skip_update` থাকলে তা সরান বা `0` করুন:**
   `buildozer.spec`-এর `[app]` সেকশনে যদি `android.skip_update = 1` লেখা থাকে, তবে সেটি মুছে দিন বা `android.skip_update = 0` করে দিন। *(এই সেটিংটি অন থাকলে Buildozer নতুন SDK/build-tools ইনস্টল করে না।)*[cite: 26]
2. **SDK ও API লেভেল ঠিক রাখুন:**
   `buildozer.spec`-এ `android.api` এবং `android.minapi` (যেমন `android.api = 33` বা `34`, `android.minapi = 21`) সঠিকভাবে সেট করা আছে কি না দেখুন।
3. **পরিবর্তনগুলো Commit ও Push করুন:**
   `android_app/buildozer.spec` সেভ করে `main` ব্রাঞ্চে পুশ করুন[cite: 24]।

---

### ২. ওয়ার্কফ্লোতে `yes |` এর বদলে নিরাপদ কমান্ড ব্যবহার করুন

লগে দেখা যাচ্ছে `yes: standard output: broken pipe`[cite: 26]। যখন Buildozer-এর কোনো প্রম্পট না থাকে বা প্রসেস আগে থেকেই `exit code 1` দিয়ে বের হয়ে যায়, তখন `yes |` পাইপ ভেঙে এ রকম মেসেজ দেখায়[cite: 26]। ওয়ার্কফ্লোতে `yes | buildozer android debug`-এর বদলে সরাসরি `buildozer android debug` (বা `ANDROID_ACCEPT_SDK_LICENSE=1`) ব্যবহার করাই পরিষ্কার:

```yaml
      - name: Build APK with Buildozer
        working-directory: android_app
        run: |
          buildozer android debug
