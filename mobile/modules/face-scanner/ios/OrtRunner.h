#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// One ONNX model, run with ONNX Runtime (through Core ML when it can). Thread-safe.
@interface OrtRunner : NSObject
@property(nonatomic, readonly) BOOL usesCoreML;
- (nullable instancetype)initWithModelPath:(NSString *)path coreML:(BOOL)coreML cacheDir:(NSString *)cacheDir error:(NSError **)error;
/// Runs the model on one float32 input named "input"; returns each named float32 output.
- (nullable NSDictionary<NSString *, NSData *> *)run:(NSData *)input
                                               shape:(NSArray<NSNumber *> *)shape
                                             outputs:(NSArray<NSString *> *)outputs
                                               error:(NSError **)error;
@end

NS_ASSUME_NONNULL_END
