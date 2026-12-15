Pod::Spec.new do |s|
  s.name           = 'FaceScanner'
  s.version        = '1.0.0'
  s.summary        = 'Finds faces and makes face fingerprints on device'
  s.description    = 'RetinaFace detection and TFace IR-50 recognition with ONNX Runtime and Core ML'
  s.author         = ''
  s.homepage       = 'https://photofinder.dev'
  s.license        = 'MIT'
  s.platforms      = { :ios => '16.4' }
  s.source         = { git: '' }
  s.static_framework = true

  s.dependency 'ExpoModulesCore'
  # ONNX Runtime 1.32.0 for iOS, from Microsoft's NuGet package (scripts/fetch-models.sh).
  s.vendored_frameworks = 'vendor/onnxruntime.xcframework'
  s.frameworks = 'CoreML', 'Foundation', 'BackgroundTasks'
  s.libraries = 'c++', 'z', 'sqlite3'

  s.pod_target_xcconfig = {
    'DEFINES_MODULE' => 'YES',
    'SWIFT_OPTIMIZATION_LEVEL' => '-O',
    'GCC_OPTIMIZATION_LEVEL' => '3',
    'CLANG_CXX_LANGUAGE_STANDARD' => 'c++17',
  }

  s.source_files = "*.{h,m,mm,swift}"
  s.public_header_files = "OrtRunner.h"
  # Fetched by scripts/fetch-models.sh; too big for git.
  s.resource_bundles = { 'FaceScannerModels' => ['models/*.onnx'] }
end
