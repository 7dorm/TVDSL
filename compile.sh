python3 -B -m project.compiler compile project/examples/final/array_and_sqrt.funny -o project/build/array_and_sqrt

java -cp project/build/array_and_sqrt FunnyLauncher reverse '[1,2,3,4]'
# [4, 3, 2, 1]

java -cp project/build/array_and_sqrt FunnyLauncher sqrtint 20
# 4