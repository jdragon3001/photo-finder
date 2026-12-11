#import "OrtRunner.h"
#include <onnxruntime/onnxruntime_cxx_api.h>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

static Ort::Env &SharedEnv() {
  static Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "photofinder");
  return env;
}

static NSError *Fail(const std::exception &e) {
  return [NSError errorWithDomain:@"OrtRunner" code:1
                         userInfo:@{NSLocalizedDescriptionKey : [NSString stringWithUTF8String:e.what()]}];
}

@implementation OrtRunner {
  std::unique_ptr<Ort::Session> _session;
}

- (instancetype)initWithModelPath:(NSString *)path coreML:(BOOL)useCoreML cacheDir:(NSString *)cacheDir error:(NSError **)error {
  if (!(self = [super init])) return nil;
  try {
    Ort::SessionOptions opts;
    opts.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
    if (useCoreML) try {
      std::unordered_map<std::string, std::string> coreml{
          {"ModelFormat", "MLProgram"},
          {"MLComputeUnits", "CPUAndNeuralEngine"},  // the GPU is off limits in the background
          {"RequireStaticInputShapes", "1"},
          {"ModelCacheDirectory", cacheDir.UTF8String},
      };
      opts.AppendExecutionProvider("CoreML", coreml);
      _usesCoreML = YES;
    } catch (const std::exception &) {
      _usesCoreML = NO;  // falls back to the CPU
    }
    _session = std::make_unique<Ort::Session>(SharedEnv(), path.UTF8String, opts);
  } catch (const std::exception &e) {
    if (error) *error = Fail(e);
    return nil;
  }
  return self;
}

- (NSDictionary<NSString *, NSData *> *)run:(NSData *)input
                                     shape:(NSArray<NSNumber *> *)shape
                                   outputs:(NSArray<NSString *> *)outputs
                                     error:(NSError **)error {
  try {
    std::vector<int64_t> dims;
    for (NSNumber *n in shape) dims.push_back(n.longLongValue);
    auto mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    auto tensor = Ort::Value::CreateTensor<float>(mem, (float *)input.bytes, input.length / sizeof(float), dims.data(), dims.size());
    const char *inName = "input";
    std::vector<const char *> outNames;
    for (NSString *o in outputs) outNames.push_back(o.UTF8String);
    auto results = _session->Run(Ort::RunOptions{nullptr}, &inName, &tensor, 1, outNames.data(), outNames.size());
    NSMutableDictionary *out = [NSMutableDictionary dictionary];
    for (size_t i = 0; i < results.size(); i++) {
      size_t count = results[i].GetTensorTypeAndShapeInfo().GetElementCount();
      out[outputs[i]] = [NSData dataWithBytes:results[i].GetTensorData<float>() length:count * sizeof(float)];
    }
    return out;
  } catch (const std::exception &e) {
    if (error) *error = Fail(e);
    return nil;
  }
}

@end
