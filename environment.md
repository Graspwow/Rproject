# 环境问题解决

问题：
1、ppt解析报错 no model name 'aspose'
aspose-slides==24.9.0
2、`The type initializer for 'Gdip' threw an exception. ---> DllNotFoundException: Unable to load shared library 'libgdiplus' or one of its dependencies. In order to help diagnose loading problems, consider setting the LD_DEBUG environment variable: liblibgdiplus: cannot open shared object file: No such file or directory`

```bash
sudo apt-get install libgdiplus
# 环境遍历中新增
vim ~/.zshrc
export LD_DEBUG=libs
source  ~/.zshrc

```

# bug追踪

1、 解析器bug table解析器，官网
https://github.com/infiniflow/ragflow/issues/1250
未解决

