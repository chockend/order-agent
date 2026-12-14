import asyncio
import time

async def boil_water():
    print("1. 开始烧水（需要 3 秒）...")
    await asyncio.sleep(3)  # 遇到耗时的等待，把 CPU 借出去，不在这干站着
    print("4. 水烧开了！")

async def fry_egg():
    print("2. 开始煎蛋（需要 2 秒）...")
    await asyncio.sleep(2)  # 同样把 CPU 借出去
    print("3. 蛋煎好了！")

async def main():
    start = time.time()
    # asyncio.gather 的意思：把两个任务同时丢进任务池，一起开跑！
    await asyncio.gather(boil_water(), fry_egg())
    print(f"全部搞定，总耗时：{time.time() - start:.1f} 秒")

if __name__ == "__main__":
    asyncio.run(main())